window.BENCHMARK_DATA = {
  "lastUpdate": 1798757132358,
  "repoUrl": "https://github.com/gaspatchio/gaspatchio",
  "entries": {
    "Gaspatchio vs Lifelib": [
      {
        "commit": {
          "author": {
            "email": "matt@opioinc.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "matt@opioinc.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "distinct": true,
          "id": "e68f4e0d78ae2b80ac60932bb2f1c6ff58a9bbf7",
          "message": "ci(evals): enable Gaspatchio vs Lifelib comparison on the public repo\n\nBENCHMARKS_DEPLOY_KEY (read-only deploy key for opioinc/gaspatchio-benchmarks)\nis now configured as an Actions secret on gaspatchio/gaspatchio, so the\ncomparison job can clone the lifelib reference data. Restore its normal trigger\n(schedule / dispatch / push-main / benchmark label); it runs on the free\nstandard runners with the other public suites and publishes to dev/comparison.",
          "timestamp": "2026-07-07T14:57:55+12:00",
          "tree_id": "9765b961fc48b4d840b2c4c8a2229bb01a04a978",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/e68f4e0d78ae2b80ac60932bb2f1c6ff58a9bbf7"
        },
        "date": 1783393551815,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.857,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.575,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.145,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 55.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 4.935,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 34.03,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.349,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2865.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 15.834,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 63.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 45.37,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.745,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5730.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 13.029,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 767.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 7.47,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 16.283,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6141.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 98.874,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 1011.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 6.07,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "matt@opioinc.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "matt@opioinc.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "distinct": true,
          "id": "2a761959f16118a54710c92dcaefbe319aad46d1",
          "message": "ci(evals): give Criterion Windows headroom (40m timeout + rust-cache)\n\nThe Criterion benchmark job timed out at 20 minutes on the free\nwindows-latest runner: an uncached cargo bench compiles polars +\ncriterion from scratch, which exceeds 20m on Windows (Linux fits).\nGitHub cancelled the job, so dev/bench-windows never populated.\n\nBump the job timeout to 40m and add Swatinem/rust-cache. Only compiled\ndependencies are cached; the bench crate is rebuilt and run fresh each\ntime, so measured numbers stay accurate while warm builds land well\ninside the window.",
          "timestamp": "2026-07-07T15:22:29+12:00",
          "tree_id": "011e6dec1adf87b40e025acc9c1fc5e828926a01",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/2a761959f16118a54710c92dcaefbe319aad46d1"
        },
        "date": 1783395096498,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.626,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.733,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.179,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 44.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.738,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 32.06,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.416,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2403.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.163,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 48.47,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.299,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4349.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.172,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 618.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 7.03,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.638,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4621.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 118.629,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 843,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.48,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "0d479c24928f2489239063e39a27f2ec73d5ff71",
          "message": "fix(scenarios): gate auto-search probes so measuring a batch can never OOM the box (#8)\n\nfor_each_scenario(batch_size=\"auto\") resolved batch size by running each\nladder rung and checking the memory budget only after the probe returned.\nA probe larger than physical memory dies mid-collect() -- before its peak\nis recorded and before any back-off logic can run -- so the search itself\ncould kill the process (or the whole runner). Observed on the CI scenario\nbenchmark's 10-scenario x 100K-policy cell: b=1 measured 3.1 GB and fit,\nthen the b=4 streaming probe demanded ~11.5 GB on a 16 GB runner\n(Windows measured 11,226 MB on the same cell and survived only because\nits pagefile absorbed the spike). Reproduced under a 4 GB cgroup:\nkernel OOMKilled=true during probe #2, no clean error.\n\nGate every rung after the first by linear extrapolation from the last\nmeasured rung (peak grows at most linearly in batch for the scenario\ncross-join; measured ratios were 3.0-3.7x, so the prediction\nover-estimates). A rung whose predicted peak already fails the fits test\ncould never be selected, so probing it pays an unbounded memory cost for\nzero information. With the gate, the same 4 GB container cell completes\nin 7.5 s at batch=1 instead of being killed; runs that previously paid a\ndoomed probe get faster as well as safe.\n\nNo new constants: the gate reuses the measured peak, the actual batch\nratio, and the existing safety_margin/budget. Residual risk documented:\nthe first rung (streaming b=1) has no prior to predict from.\n\nIrreducibleCellError's contract ('fails loudly ... rather than being\nOOM-killed by the kernel mid-collect()') now holds on the probe path.",
          "timestamp": "2026-07-07T21:59:48+12:00",
          "tree_id": "61f872c9021500063c716ee9dc611a8de86aaafe",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/0d479c24928f2489239063e39a27f2ec73d5ff71"
        },
        "date": 1783418926070,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.65,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.685,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.167,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 47.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.923,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 35.47,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.414,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2415.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.155,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 48.68,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.296,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4355.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.208,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 617,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 7.06,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.585,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4632.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 118.844,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 841.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.51,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "346d4662b985d7a4a128252ba7c83d468ed010a0",
          "message": "fix(scenarios): probe gate predicts super-linear streaming cross-join peaks (#10)\n\nThe gate from the previous fix extrapolated a rung's peak linearly in\nbatch size from the last measured rung. Field falsification on the CI\n10sc x 100K cell: b=1 measured ~1.3 GB on the 4-core runner, so a linear\nprediction put b=4 within the 7.7 GB budget -- but the actual b=4 demand\nwas ~11.5 GB (8.6x the b=1 rung, 2.2x ABOVE linear; the Polars #20786\ncross-join inflation is super-linear in batch at high policy counts) and\nthe probe killed the runner again. Locally-measured 1K-10K ratios\n(3.0-3.7x, sub-linear) do not extrapolate to 100K: the scaling law\nitself changes with scale.\n\nMultiply the gate's linear prediction by streaming_batch_inflation\n(3.0, a named SizingDefaults constant chosen above the worst observed\n2.2x excess). Checked against every measured cell: 1K/10K cells keep\ntheir current batch choices; the 100K killer rung is now gated; the one\nbehavioral downgrade is 1000sc x 1K picking b=16 over b=64 (~8% slower)\n-- reliability over peak throughput. Over-predicting costs at most a\nsmaller batch; under-predicting costs the process.\n\nNew test pins the factor: a budget that a bare-linear gate would pass\n(100 MB peak, 1 GB budget -> linear 520 MB) must still skip the b=4\nprobe (inflated 1560 MB).",
          "timestamp": "2026-07-08T09:21:41+12:00",
          "tree_id": "7aeae535b10b4a974f6d35471b9d4bb10dcb7a20",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/346d4662b985d7a4a128252ba7c83d468ed010a0"
        },
        "date": 1783459908059,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.621,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.707,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.169,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 47.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.783,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 34.22,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.42,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2381,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.216,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 48.13,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.354,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4248.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.24,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 615.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.9,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.864,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4573.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 119.195,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 839,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.45,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "56797ef297e3cd76a5a9de4b474a89ce1fe7d28e",
          "message": "fix(scenarios): floor probe peaks at frame size; bench cells get fresh processes (#11)\n\n* fix(scenarios): floor probe peaks at frame size; bench cells get fresh processes\n\nThird and deepest layer of the auto-search OOM fix: the gate's INPUT was\nbroken. Probe peaks are measured as RSS delta-over-baseline -- but in a\nprocess with retained allocator pools, a batch can be served entirely\nfrom pooled memory: RSS never grows and the sampler reads ~0. Observed\nlive on CI (probes: [b1/streaming=0MB+fits]) -- any prediction\nmultiplied from that zero is blind, so the gate launched an unaffordable\nprobe and the runner died again. The budget also collapsed across bench\ncells (7148 -> 3094 MB) because base RSS includes the pools.\n\nLibrary: floor each batch's measured peak with the materialised frame's\nestimated_size() -- the frame's bytes are live memory at peak regardless\nof where the allocator got them. This is the same floor the policy axis\nhas always applied to its seed measurement (_spill/_aggregated).\n\nBench: run each grid cell of run_scenario_benchmarks.py in a fresh\ninterpreter (the pattern scenario_batch_search_bench already uses for\nits floor workers): clean allocator baseline, honest probe measurements,\nfull budget per cell -- and a kernel-killed cell now loses one cell, not\nthe whole run. Child stderr is inherited so probe-ladder lines stream\ninto the CI log.\n\nNew test pins the pool-reuse lie: with the sampler forced to read 0 and\na budget the frame fits at b=1, the b=4 rung must still be gated and the\nrecorded rung peak must be the floor, not the lie.\n\n* fix(evals): distinguish cell kills from cell errors; bound cell wall clock\n\nReview feedback (Greptile, both accepted): the subprocess wrapper treated\nevery childless exit as a benign skip and had no per-cell timeout.\n\n- A clean nonzero exit with no result is a real error (import failure,\n  bug) -- raise so CI fails instead of publishing an incomplete benchmark\n  as green. Only signal kills (negative returncode, e.g. kernel OOM) and\n  timeouts are tolerated as one-cell losses, which is what the isolation\n  is for.\n- Cap each cell at 30 min (heaviest legitimate cell ~6 min) so one wedged\n  cell cannot eat the job timeout and lose every other cell's output.\n\nVerified: happy path returns metrics; a crashing child (missing points\nfile) raises RuntimeError in the parent.",
          "timestamp": "2026-07-08T10:34:49+12:00",
          "tree_id": "78eea24f36fce56777dfd384309a09753d470d54",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/56797ef297e3cd76a5a9de4b474a89ce1fe7d28e"
        },
        "date": 1783464238979,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.594,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.71,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.172,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 46.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.665,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 32.94,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.417,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2398.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 19.975,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 50.1,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 47.9,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.297,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4353.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.064,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 622.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.99,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.566,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4636.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 119.801,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 834.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.56,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "matt@opioinc.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "matt@opioinc.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "distinct": true,
          "id": "ec906df4330539df20b2913be4e9c199e4e1f1e8",
          "message": "ci(evals): run scenario benchmarks on every push to main\n\nThe scenario suite now completes reliably on free standard runners: the\nauto-search OOM chain is fixed (#8/#10/#11 gate + inflation + frame\nfloor) and the bench tolerates irreducible cells and isolates each cell\nin a fresh process (#9/#11). Validated on dispatch run 28903417786 --\nthe 10sc x 100K cell completes at batch=1 in 209s/6.5GB with the gate\nblocking the b=4 probe (probes: [b1/streaming=3198MB+fits] budget=7275MB).\n\nAdd push-to-main to the job's trigger so dev/scenario-bench{,-windows}\naccumulate a data point per merge, like the other benchmark suites.",
          "timestamp": "2026-07-08T10:56:32+12:00",
          "tree_id": "bf4e7d57e8e151dc257a9212034540677f13eb31",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/ec906df4330539df20b2913be4e9c199e4e1f1e8"
        },
        "date": 1783465559083,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.7,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.747,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.176,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 45.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.917,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 33.62,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.428,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2336.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.974,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 47.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 49,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.343,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4268,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.978,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 589,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 7.25,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.925,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4561,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 119.553,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 836.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.45,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "matt@opioinc.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "matt@opioinc.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "distinct": true,
          "id": "ed0903dced967f4e847e6d58e3e6c5cdaa3a58f4",
          "message": "release: v0.5.3",
          "timestamp": "2026-07-08T12:06:26+12:00",
          "tree_id": "1f26e1d201ebd4d1b166b0280e6c9f758cccbe90",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/ed0903dced967f4e847e6d58e3e6c5cdaa3a58f4"
        },
        "date": 1783469719856,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.614,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.68,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.172,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 46.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.696,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 33.12,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.42,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2381,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.012,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 50,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 47.65,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.346,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4262.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.028,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 623.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.83,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 22.001,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4545.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 118.484,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 844,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.39,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "matt@opioinc.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "matt@opioinc.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "distinct": true,
          "id": "a4bfc5580c9525d19b28149ccc143914010a4597",
          "message": "ci: drop develop from workflow triggers\n\nThe public repo is trunk-based: develop was a launch-era leftover whose\ncontent is fully contained in main (post-release fixes landed via squash\nPR #7), and the branch has been deleted. Feature branches PR straight to\nmain; releases are signed tags on main.",
          "timestamp": "2026-07-08T13:30:41+12:00",
          "tree_id": "81d5b3dcfb5f2545f7642c835393e05f38f4c47d",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/a4bfc5580c9525d19b28149ccc143914010a4597"
        },
        "date": 1783474802744,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.626,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.71,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.165,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 48.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.731,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 34.73,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.426,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2347.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.469,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 48.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 48.05,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.283,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4380.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.201,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 617.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 7.1,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.228,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4710.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 120.034,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 833.1,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.65,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "bc41aa4859f2939f232cebce2f855cac1947619d",
          "message": "Bump polars to 1.42.1; rollforward extractions share one kernel call by construction (#14)\n\n* chore(deps): bump polars to 1.42.1, raise numpy cap to <2.6\n\nPolars 1.42's ColumnNotFoundError appends a query-plan dump to the\nmessage; the error formatter's first-word-before-newline heuristic\ngrabbed the dump's 'COLUMNS' token and reported the wrong column name.\nThe extraction now tries the quoted-name patterns first and confines\nthe legacy bare-word fallback to the message header, handling both the\nold and new formats.\n\nSupersedes dependabot PR #6, whose stale branch also predated the\nformatter fix and the v0.5.2/0.5.3 correctness work.\n\n* perf(rollforward): one kernel call per compiled rollforward, by construction\n\nMultiple extractions from one compiled rollforward were meant to share a\nsingle kernel call, but the mechanism was outsourced: the collector\ncached one plugin Expr and relied on the Polars optimiser's CSE pass to\ndeduplicate the .struct.field() reads. Polars 1.42 stopped applying CSE\nto plugin expressions (they may be non-deterministic), and in real\nworksheet-style models CSE never applied anyway — each 'af.x = ...' is\nits own with_columns node, so a K-state rollforward has always cost K\nfull kernel runs. The release-gate test only ever passed because it\npacked both extractions into a single with_columns.\n\nThe guarantee is now structural. CompiledRollforward carries the\nexpression surface directly — compiled.expr_for(state) /\ncompiled.increment_for(label) — returning references to one hidden\nstruct column named by the model fingerprint. ActuarialFrame\nmaterialises that column the first time an assigned expression\nreferences it (a fingerprint-keyed registry supplies the plugin expr)\nand, as it always has, strips __rollforward_* columns from collected\noutput. The plan is auditable: explain() shows one plugin node plus\ncheap field reads, on any polars version.\n\nRollforwardCollector stays as a deprecated facade with its old\nself-contained-expression semantics — kernel tests and raw-Polars usage\nkeep working unchanged — and compiled.plugin_expr() is the documented\nescape hatch outside ActuarialFrame. Tutorials move to the new surface\n(one line and one import shorter). The release gate now asserts the\nstacked-assignment pattern models actually use.\n\n* fix(curves): satisfy numpy 2.5 stubs in svensson tau grid; review polish\n\nThree follow-ups from CI and review on the polars/numpy bump:\n\n- numpy 2.5's stubs type ndarray iteration as np.float64, so reusing the\n  tau1/tau2 loop names for _refine_taus's plain-float results failed\n  mypy inside stubtest (the only CI failure — local resolve had numpy\n  2.1.3; CI resolves fresh). The grid-scan candidates get their own\n  names, which they deserved anyway.\n\n- CompiledRollforward builds its plugin expr once per instance\n  (cached_property, same pattern as _hidden_column) instead of\n  rebuilding one per extraction for setdefault to discard.\n\n- New wide-frame release-gate test (23 columns, past the\n  incremental-schema threshold) locks the cache self-heal invariant the\n  materialisation hook relies on: the dirty flag set by materialising\n  must be deep-resolved through the _schema property before\n  _apply_incremental_schema snapshots the cache. Review flagged the\n  snapshot as a staleness risk; investigation showed\n  _resolve_assigned_dtype's property read (column/shape.py:148) always\n  refreshes first, and this test fails if that ordering ever changes.\n\n* docs(skills): teach compiled.expr_for, not the deprecated collector\n\nThe delta detector in gaspatchio-docs correctly reports nothing to fix\n(RollforwardCollector still exists with an unchanged signature), but\nprose teaching a deprecated pattern is its designed blind spot — the\nmodel-building symbol table and the model-review antipatterns example\nnow show the blessed CompiledRollforward.expr_for surface.",
          "timestamp": "2026-07-08T16:44:15+12:00",
          "tree_id": "8d6a39ef8c423639457a09bb9389928d06edde0d",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/bc41aa4859f2939f232cebce2f855cac1947619d"
        },
        "date": 1783486391518,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.634,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.719,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.184,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 43.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.852,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 31.8,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.433,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2309.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.45,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 48.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 47.23,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.358,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4240.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.609,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 602.1,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 7.04,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.88,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4570.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 118.569,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 843.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.42,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "5a02e98c45f779e8734e9567afb0e326a8c50223",
          "message": "ci(release): build windows/macos wheels one interpreter per matrix leg (#15)\n\nThe v0.5.3-era wheel jobs built cp312/313/314 sequentially in one job via\n--find-interpreter. Measured on the first warm run after #12: the rust-cache\nhit exactly but windows still took 44 min (vs 51 cold), because the polars\nstack sits inside pyo3's dependency cone — every interpreter change\nrecompiles all 29 crates (~14 min), and the three sequential builds thrash\none target dir, so the saved cache only ever holds the last interpreter's\nartifacts and the expensive layer never hits.\n\nSplitting the interpreter into the matrix makes each leg build exactly one\nCPython (-i pinned to setup-python's interpreter), with its own cache key\nand artifact name. Legs run in parallel (~15 min wall-clock cold), and each\ncache holds one config so warm runs rebuild only the gaspatchio crates.\nThe release job's wheels-* download pattern picks up the renamed artifacts\nunchanged; the wheel set stays exactly cp312/313/314 per platform.",
          "timestamp": "2026-07-08T20:56:25+12:00",
          "tree_id": "ccc463340528e69b4b6820ec2f7842b994fc3ce0",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/5a02e98c45f779e8734e9567afb0e326a8c50223"
        },
        "date": 1783501520926,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.648,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.744,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.179,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 44.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.775,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 32.26,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.429,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2331,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.263,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 47.23,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.345,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4264.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.675,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 599.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 7.11,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.829,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4581.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 117.135,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 853.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.37,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "5a02e98c45f779e8734e9567afb0e326a8c50223",
          "message": "ci(release): build windows/macos wheels one interpreter per matrix leg (#15)\n\nThe v0.5.3-era wheel jobs built cp312/313/314 sequentially in one job via\n--find-interpreter. Measured on the first warm run after #12: the rust-cache\nhit exactly but windows still took 44 min (vs 51 cold), because the polars\nstack sits inside pyo3's dependency cone — every interpreter change\nrecompiles all 29 crates (~14 min), and the three sequential builds thrash\none target dir, so the saved cache only ever holds the last interpreter's\nartifacts and the expensive layer never hits.\n\nSplitting the interpreter into the matrix makes each leg build exactly one\nCPython (-i pinned to setup-python's interpreter), with its own cache key\nand artifact name. Legs run in parallel (~15 min wall-clock cold), and each\ncache holds one config so warm runs rebuild only the gaspatchio crates.\nThe release job's wheels-* download pattern picks up the renamed artifacts\nunchanged; the wheel set stays exactly cp312/313/314 per platform.",
          "timestamp": "2026-07-08T08:56:25Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/5a02e98c45f779e8734e9567afb0e326a8c50223"
        },
        "date": 1783922808290,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.697,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.835,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.199,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 40.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.873,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 29.51,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.431,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2320.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.289,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 47.07,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.301,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4345.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 17.303,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 577.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 7.52,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.416,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4669.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 125.53,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 796.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.86,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "5a02e98c45f779e8734e9567afb0e326a8c50223",
          "message": "ci(release): build windows/macos wheels one interpreter per matrix leg (#15)\n\nThe v0.5.3-era wheel jobs built cp312/313/314 sequentially in one job via\n--find-interpreter. Measured on the first warm run after #12: the rust-cache\nhit exactly but windows still took 44 min (vs 51 cold), because the polars\nstack sits inside pyo3's dependency cone — every interpreter change\nrecompiles all 29 crates (~14 min), and the three sequential builds thrash\none target dir, so the saved cache only ever holds the last interpreter's\nartifacts and the expensive layer never hits.\n\nSplitting the interpreter into the matrix makes each leg build exactly one\nCPython (-i pinned to setup-python's interpreter), with its own cache key\nand artifact name. Legs run in parallel (~15 min wall-clock cold), and each\ncache holds one config so warm runs rebuild only the gaspatchio crates.\nThe release job's wheels-* download pattern picks up the renamed artifacts\nunchanged; the wheel set stays exactly cp312/313/314 per platform.",
          "timestamp": "2026-07-08T08:56:25Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/5a02e98c45f779e8734e9567afb0e326a8c50223"
        },
        "date": 1784527655089,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.628,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.758,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.175,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 45.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.731,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 32.75,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.44,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2272.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.168,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 45.84,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.453,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4076.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.458,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 607.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.71,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 22.764,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4392.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 118.788,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 841.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.22,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "f7b2b0e8b14d9c2615b8304faf62cec38bb84502",
          "message": "Apply the documented dimensions rename mapping; invite private bug reports (#32)\n\n* fix(assumptions): apply the documented dimensions rename mapping\n\nThe dimensions dict is documented as mapping YOUR name -> SOURCE column\nname, but the string-shorthand conversion built DataDimension(source)\nand discarded the dict key: rename_to was never set, the processed\ntable kept the source column names, and lookup() failed with \"No value\nprovided for key column '<source name>'\". Every shipped example uses\nidentity mappings, so the rename path had never worked.\n\n- Shorthand entries now wire rename_to=dim_name (identity mappings are\n  a no-op).\n- An explicit DataDimension under a differing dict key gets the same\n  default; a user-set rename_to still controls the processed column\n  name, and lookup() translates it back so lookups always speak the\n  dimension-dict vocabulary.\n- The 'shouldn't happen' error now reports both vocabularies when a\n  custom dimension produces an unmatched column name.\n\nFixes #30. Reported via a private field report.\n\n* docs(security): invite private bug reports with an anonymisation promise\n\nMany gaspatchio users work at insurers and cannot post code publicly.\nDocument the intake path: any bug may be reported by email; confirmed\nbugs get a public tracking issue with a rewritten neutral reproduction,\nno names, employers, or model details, and opt-in-only credit.\n\n* fix(assumptions): preserve renamed dimensions through shock reconstruction\n\nReview follow-up (greptile P1 on #32): with_shock/from_shocks rebuild a\nTable from its PROCESSED frame but generated identity dimension specs\nfrom the dict keys (with_shock via a column_name attribute that\nDataDimension does not even have), so any dimension whose processed\ncolumn name differs from its key — an explicit\nDataDimension(rename_to=...) — failed reconstruction with 'Column not\nfound'.\n\n_reconstruction_dimensions() maps each dimension key to its processed\ncolumn name; all three reconstruction sites use it, computed from the\ntable actually supplying the source frame (after with_shock, an\nexplicit rename_to has already collapsed to the dimension name). The\nlookup vocabulary is preserved through arbitrary shock chains.\n\n* fix(assumptions): honour non-Data dimension output names in lookup and reconstruction\n\nReview follow-up (second greptile P1 on #32): Melt/Categorical/Computed\ndimensions surface their processed column via their  field, which\nmay differ from the dimensions-dict key. The lookup translation and\n_reconstruction_dimensions() only handled DataDimension, so such tables\nfailed lookup('No value provided for key column') and failed shock\nreconstruction against a nonexistent column.\n\nBoth now map , so the lookup\nvocabulary (the dict keys) holds for every dimension type, through\nwith_shock and both from_shocks branches. Regression test: a\nMeltDimension named differently from its dict key, looked up and\nshocked.\n\n* chore(deps): pin ruff — the docstring-example linter is version-sensitive\n\nCI resolves dev dependencies fresh (no lockfile ships in this repo), so\nruff>=0.11.10 floated to yesterday's 0.16.0 release, whose changed I001\nimport-sorting behaviour failed ~70 docstring-example lint tests on\nevery PR regardless of its diff. Pin to the version the examples are\nwritten against; the systemic reproducibility fix is tracked in #33.",
          "timestamp": "2026-07-26T15:07:38+12:00",
          "tree_id": "ff0d146f3b39a49d30ba833252f1dea60226af9f",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/f7b2b0e8b14d9c2615b8304faf62cec38bb84502"
        },
        "date": 1785035979976,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.808,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.996,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.581,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 13.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.874,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 10.11,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.439,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2277.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.324,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 46.3,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.425,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4123.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.221,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 616.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.69,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 22.652,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4414.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 118.719,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 842.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.24,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "e4d56ffbf66afaf6eedf366d53a4c3e9a676a8cd",
          "message": "Issue-tracking scheme: triage labels, templates, release notes, public roadmap policy (#34)\n\n* chore(github): issue templates with auto-triage labels and release-notes config\n\nBug reports now open with bug + needs-triage applied automatically, and the\ntemplate points insurer-employed reporters at the private email intake from\nSECURITY.md. release.yml gives auto-generated release notes keyed off PR\nlabels (bug / enhancement / documentation), with ignore-for-release as the\nopt-out.\n\n* docs: public roadmap policy and bug-lifecycle trail\n\nDocuments the label lifecycle a reporter can watch (needs-triage -> confirmed\n-> pending-release -> released via milestone) and the placeholder-issue model\nfor larger features (roadmap + exploring/building/shipped), including the\ncomment-before-building note for contributors and a non-commitment disclaimer.",
          "timestamp": "2026-07-27T10:20:08+12:00",
          "tree_id": "069536837f93ad61d285546ce8eed09794dec759",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/e4d56ffbf66afaf6eedf366d53a4c3e9a676a8cd"
        },
        "date": 1785104990005,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.893,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.649,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.25,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 32,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 6.037,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 24.15,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.448,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2232.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 21.418,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 46.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 47.81,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.479,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4033.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 17.202,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 581.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.94,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 22.634,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4418.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 120.085,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 832.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.31,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "e4d56ffbf66afaf6eedf366d53a4c3e9a676a8cd",
          "message": "Issue-tracking scheme: triage labels, templates, release notes, public roadmap policy (#34)\n\n* chore(github): issue templates with auto-triage labels and release-notes config\n\nBug reports now open with bug + needs-triage applied automatically, and the\ntemplate points insurer-employed reporters at the private email intake from\nSECURITY.md. release.yml gives auto-generated release notes keyed off PR\nlabels (bug / enhancement / documentation), with ignore-for-release as the\nopt-out.\n\n* docs: public roadmap policy and bug-lifecycle trail\n\nDocuments the label lifecycle a reporter can watch (needs-triage -> confirmed\n-> pending-release -> released via milestone) and the placeholder-issue model\nfor larger features (roadmap + exploring/building/shipped), including the\ncomment-before-building note for contributors and a non-commitment disclaimer.",
          "timestamp": "2026-07-26T22:20:08Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/e4d56ffbf66afaf6eedf366d53a4c3e9a676a8cd"
        },
        "date": 1785133540805,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.899,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.948,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.2,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 40,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 6.337,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 31.68,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.447,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2237.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 21.463,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 46.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 48.02,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.451,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4080,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 17.088,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 585.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.97,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 22.565,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4431.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 120.803,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 827.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.35,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "0fd6835f1968741dc6e09a2194d9ca85922449a0",
          "message": "Load the principles into agent context; make CI dependency resolution reproducible (#33) (#44)\n\n* docs(principles): load the north star into every agent session\n\nThe published principles (gaspatchio.dev/principles) lived only in the docs\nrepository. CLAUDE.md imported the AGENTS.md rule sets and nothing else, so\nneither a contributor nor a coding agent working in this repo ever saw the\npositions the framework actually takes — design decisions and bug triage were\nbeing argued without the thing they should be argued against.\n\nAdd PRINCIPLES.md as the in-repo copy (the published page stays canonical for\nwording) and import it from CLAUDE.md ahead of the rule sets. The seven\none-liners also go inline in AGENTS.md, so agents that do not follow links\nstill get the north star.\n\nTwo things the source document leaves implicit are made explicit here: the\nresolution of its central tension — be liberal about the shapes you accept, be\nstrict about the meanings you infer — and that\nref/21-kaizen/01-rails-inspired-principles.md is superseded where it conflicts,\nnotably its \"Magic That Makes Sense\" section, which \"Sharp knives, no magic\"\nrejects.\n\n.github/copilot-instructions.md is generated from AGENTS.md; regenerated.\n\n* ci(deps): track uv.lock and install with --locked (#33)\n\nCI resolved dev dependencies fresh on every run, so a pull request's result\ndepended on what PyPI had released that morning rather than on its own diff.\nOn 2026-07-25 ruff floated to 0.16.0 and its changed I001 behaviour failed\n~70 docstring-example tests on a PR that touched none of them, and would have\nfailed every later PR and push to main identically. The lockfile already\nexisted but was gitignored, so laptops were reproducible and CI was not — the\nworst arrangement, because it hid the problem locally.\n\nTrack bindings/python/uv.lock and install it with `uv sync --locked` at all\ntwelve sync sites. Eleven were still floating, including evals.yml, which runs\non every push to main. The ruff pin comment in bindings/python/pyproject.toml\nsaid \"no lockfile ships in this repo\"; that is no longer true, so it now\ndescribes what the pin is actually for.\n\nAlso add a repository-root pyproject.toml declaring the workspace boundary.\nWithout it uv walks up out of the repository looking for a workspace root and,\nin a local multi-repo checkout, resolves against sibling repositories — so\n`uv run` from the repository root failed with a dependency conflict belonging\nto another project entirely, which is the first thing AGENTS.md's bare\n`uv run` examples would hit. bindings/python is excluded rather than made a\nmember: as a member, uv relocates the environment and lockfile to the\nrepository root, orphaning the lockfile CI expects and forcing every\ncontributor into a full Rust rebuild. AGENTS.md now states the working\ndirectory instead of leaving it implied.\n\nVerified: 2644 passed, 8 skipped, 5 xfailed, 1 xpassed.\n\n* docs(ref): design for the v0.6.0 outstanding-issue batch\n\nTriage of the ten issues left open after #21-#30 merged: eight to fix, one\nalready done on this branch, one deferred. Every verdict is justified against\nPRINCIPLES.md by name, which is newly possible now that the principles load\nwith the repository rules.\n\nTwo verdicts depart from what the issues themselves propose, and the reasoning\nis recorded rather than left implicit:\n\n- #37 takes the targeted-error option over auto-wrapping bare strings as\n  literals. Auto-wrapping infers a meaning from a shape, which \"Sharp knives,\n  no magic\" forbids, and would silently change behaviour for anyone passing a\n  column name as a string.\n- #36 materialises `month` and `proj_year`, not `year`. A framework-owned\n  `year` column would collide with the calendar year that model points\n  routinely carry, and Gotcha #7 already names `proj_year` vs `year` as a\n  cause of silently-wrong stress scenarios — a fix that worsens a documented\n  trap is not a fix.\n\n#31 turned out to be narrower than \"wrong convention\": `extrapolation` is\nalready declared, defaulted, serialised across the plugin boundary, and read\nby nothing, and \"flat\" is simply applied in the wrong space for log_linear\nalone. The work is making a dead parameter live, with \"flat\" clamping the spot\nrate (coherent with linear/pchip) and \"forward\" available for market-consistent\nlong-tail discounting.\n\n#41 is deferred on capacity, not disagreement: an Excel-port path is a whole\nskill, and a bad one is worse than none.\n\n* docs(ref): drop the two-day window; every fix ships in v0.6.0\n\nThe batch was originally scoped to a two-day window, which forced a\npre-designated item to drop if the estimate proved optimistic (#39, error\nattribution). That constraint is lifted: the release is cut when the work is\ndone rather than to a date, so nothing is expendable.\n\n#39 stays last in the order, but for a different reason — it is the one item\nwhose cost cannot be estimated before starting, so it belongs off the critical\npath rather than at the front of it. PRs 1 and 2 also touch surfaces that 3-5\nbuild on (the AGENTS.md examples, the lookup error path), so landing them first\nmeans the harder work rebases onto corrected foundations.\n\nThe accepted trade-off is now recorded as a risk rather than left implicit: two\nbreaking changes (#24, #28) stay unreleased for longer, mitigated by telling\nthe field reporter directly what is coming and what it changes.\n\n* docs(ref): implementation plan for the v0.6.0 issue batch\n\nTwelve tasks across five pull requests, each with the failing test written\nfirst, the exact command to run it, and the implementation to make it pass.\nFile paths and signatures were verified against the tree rather than assumed:\nthe proxy dunders delegate to a dispatch method (so __neg__ is self.mul(-1.0)\nand inherits list shimming), the bare-string lookup key originates at\n_api.py:993, and projection.set's real signature is until=/until_value=/\nfrequency= rather than the projection_end_* names the docs still show.\n\nTwo steps deliberately direct the implementer to read code before writing:\nlocating the describe() raise from its traceback, and reading the replay\nmachinery before attempting collect-time attribution. Inventing call sites\nthat cannot be verified would be worse than pointing at the evidence.\n\n* fix(deps): bump pyasn1 to 0.6.4; document the pymdown-extensions exception\n\nTracking bindings/python/uv.lock gave the PR scanner a Python lockfile to read\nfor the first time. It reported six advisories across two packages as\n\"introduced\" by that commit — the scan of main returned an empty result set\nbecause there was nothing to scan. The risk was not new, only unmeasured,\nwhich is the argument for tracking the lockfile rather than against it.\n\npyasn1 0.6.3 -> 0.6.4 clears PYSEC-2026-3455/3456/3457, GHSA-8ppf-4f7h-5ppj\nand GHSA-hm4w-wwcw-mr6r outright — remediation by lockfile bump, as this\nfile's own policy prefers.\n\nGHSA-9xwg-3r6f-jcx2 (pymdown-extensions path traversal in the b64 extension)\ncannot be remediated: the fix is 11.0.0 and marimo 0.23.13 pins\npymdown-extensions>=10.21.2,<11. It is recorded as an exception with its\nreachability stated — the package arrives through the optional `recipes`\nextra so it is absent from the published wheel's runtime closure, and\nexploitation needs the b64 extension enabled over attacker-controlled\nmarkdown, which gaspatchio never renders.\n\nVerified: uv lock --check and uv sync --locked exit 0; 2644 passed, 8 skipped,\n5 xfailed, 1 xpassed.\n\n* ci(security): apply osv-scanner.toml to every scanned lockfile\n\nosv-scanner resolves its config relative to each scanned file's own directory,\nso the root osv-scanner.toml governed Cargo.lock but never\nbindings/python/uv.lock. The GHSA-9xwg-3r6f-jcx2 exception added in the\nprevious commit was therefore inert — the scanner reported it under \"unused\nignores\" while still failing on the very advisory it named.\n\nPassing --config makes the one file authoritative for every lockfile, which\nkeeps a single reviewed exception list rather than scattering a second\nosv-scanner.toml into bindings/python.\n\nVerified locally against the real scanner image (ghcr.io/google/osv-scanner\n:v2.3.8, the version the workflow pins): without the flag it reports\nGHSA-9xwg-3r6f-jcx2 and lists the ignore as unused; with it, \"9 vulnerabilities\nfiltered, No issues found\".",
          "timestamp": "2026-07-29T11:42:06+12:00",
          "tree_id": "a9d5a2701820f06e59b432ffbdeb1fd7d5d86555",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/0fd6835f1968741dc6e09a2194d9ca85922449a0"
        },
        "date": 1785282686330,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.966,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.117,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.338,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 23.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.81,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 17.19,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.432,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2314.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.25,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 46.88,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.293,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4361.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.476,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 606.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 7.19,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.546,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4641.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 121.685,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 821.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.65,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "0863a9ce7464d48d7566ddcd787257d40f98509b",
          "message": "Papercuts: unary negation, stale quickstart, describe on list columns, timing signpost (#45)\n\n* fix(column): support unary negation on list columns (#38)\n\n`-af.some_list_column` raised \"neg operation not supported for dtype\nlist[f64]\" while `0.0 - col` and `col * -1.0` both worked, as did `.abs()`,\n`.floor()`, casts and `** 2`. Both proxies define the full arithmetic dunder\nset but omitted `__neg__`, so Python fell through to Polars' native `neg`,\nwhich has no list kernel.\n\nNegation now multiplies by -1 through the same dispatch method the other\noperators use, so it inherits list-column shimming rather than reimplementing\nit. Added to ColumnProxy and ExpressionProxy alike — the second matters because\n`-(af.col * 2.0)` negates an expression, not a column.\n\n* docs: correct the removed projection API and make the quickstart executable (#35)\n\nAGENTS.md is auto-loaded by every agent session, so its quickstart calling\n`af.date.create_projection_timeline(...)` — removed some releases ago — made\nevery downstream session start from a false premise. The parameter names had\ndrifted too, so Gotcha #2's `projection_end_value=99` was stale in the same\nway.\n\nThe sweep found four more occurrences beyond the two known ones:\n\n- skills/gaspatchio-model-building/references/mortality-tables.md\n- schedule/_schedule.py, whose docstring pointed at\n  `date.create_timeline(projection_end_value=N)`. That method does still\n  exist, but takes (start_col, end_col, freq, ...) and has never had that\n  parameter, so the reference was wrong in a way that reads as correct.\n- errors/constants.py, whose projection-end reference set predates\n  `next_anniversary` being accepted.\n\nCorrecting prose fixes today and drifts again next release, so the documented\nshape is now executed by a test, together with an assertion that the removed\nentry point stays removed.\n\n* fix(cli): describe parquet files containing list columns (#40)\n\n`gspio describe` on a file with a list<f64> column printed \"Unsupported key\ntype for array storage: List(Float64)\" and logged an ERROR, because it fed\nevery file through assumption-table detection. Reading back a run's own output\nis what the CLI's agent workflow instructs, so the documented happy path was\nthe one that misbehaved.\n\nList columns are now partitioned out before table-structure detection and\nsummarised on their own terms — inner dtype and length range. A file carrying\nthem is projection output, so describe says so and stops, rather than\nsuggesting a Table() constructor that cannot run against it. The printed\nexample now shows how to read the file back and explode a period column.\n\nTwo further problems surfaced while fixing it:\n\n- The --json payload reported list columns inside detected_dimensions, so an\n  agent following the documented workflow would have tried to key a lookup on\n  a per-period column. They now have their own `list_columns` field and are\n  excluded from the dimension analysis.\n- A frame of nothing but list columns reached value-column detection with no\n  columns left; that case now short-circuits.\n\n* docs: signpost timing conventions in the top-level guide (#42)\n\nprospective_value's beginning/end-of-period semantics were documented only in\nits docstring, so the read-AGENTS-first path could miss that timing is a choice\nat all.\n\nTwo things made this worth more than a cross-reference. The defaults are\nopposite — prospective_value defaults to end_of_period while\ncumulative_survival's rate_timing defaults to beginning_of_period — and with\nconstant rates both conventions give identical answers, so a wrong choice\nsurvives testing and only diverges once rates vary at age boundaries or on a\nreal curve. Both are now stated in a table, with the discount-factor anchoring\ncontract from #28 alongside: passing discount_factor= rather than\ndiscount_rate= means the factors must share the convention you asked for, and\nunder per-period rates the two are not a single multiplication apart.\n\nDefaults were read from accessors/projection.py rather than from `gspio docs`,\nwhose index is currently stale.\n\n* fix(cli): three defects in the list-column describe path (#40)\n\nAll three found in review, all three confirmed by reproducing them before\nfixing. Each had slipped through because the original tests only ever\nexercised a file with ONE list column, only checked the text path for an\nall-list file, and never passed --value-column at all.\n\n1. The generated example was broken for more than one list column.\n   `pl.col(\"a\", \"b\").list.len().alias(\"n_periods\")` expands to two outputs\n   sharing a name and raises DuplicateError, so the snippet printed for any\n   real projection output did not run. Each column now gets its own alias.\n   This is the defect #35 exists to prevent, shipped in the commit that fixes\n   #35.\n\n2. `--json` on a file of nothing but list columns reported a value column\n   named \"rate\" that appears nowhere in the file, and suggested code\n   referencing it. analyze_table falls back to that default on an empty\n   frame; the short-circuit added earlier covered only the text path. With no\n   scalar columns the file cannot be an assumption table, so the value column\n   is empty and the suggested code reads the parquet back instead.\n\n3. `--value-column` naming a list column was validated against the full frame\n   and accepted, then reported as an assumption-table value. It is now\n   rejected with an error naming the scalar columns that are available.\n\nEach fix ships a test verified to fail against the previous commit.\n\n* fix: address self-review findings across the papercuts batch (#38, #35, #40)\n\nFourteen findings, all in this branch's own changes. Each was reproduced\nbefore being fixed.\n\nThe serious one is #38's. `__neg__` was implemented as `mul(-1.0)`, which\nsilently widened Int64 to Float64 (and List(Int64) to List(Float64)) where\n`0 - col` had always preserved the dtype. A negated duration could no longer\nkey an integer assumption table. `mul(-1)` preserves it; a dtype assertion now\npins that. `__neg__` was also missing from _BaseProxy in proxy.pyi, so `-col`\nremained a pyright error for every user with type checking on — the fix was\ninvisible to exactly the audience that reported it.\n\n#40's list-column handling had been threaded through describe as six\nindependent special cases, and the console and JSON modes had already drifted\napart as a result. Replaced with one classification (_partition_nested_columns)\nand one shared example generator, which removes four symptoms by construction:\n\n- Array and Struct columns still reproduced the original bug verbatim;\n  is_nested() covers what isinstance(dtype, pl.List) missed, and gaspatchio's\n  own rollforward machinery puts Struct columns in frames.\n- --json still fabricated a \"rate\" value column for the realistic shape (a\n  scalar policy id alongside list columns); the previous guard only caught\n  files that were entirely lists, which no real output is.\n- sample_rows dumped whole per-period lists: a 10-column x 1200-period file\n  produced ~900 KB of JSON, destroying the context of the agent that follows\n  the documented workflow. Now 2.9 KB.\n- The printed example was not runnable for more than one list column\n  (duplicate alias) nor when the resolved path made Rich wrap it mid-statement.\n- A zero-column parquet raised IndexError; --value-column naming a scalar on a\n  mixed file silently dropped the Table example the user had asked for; the\n  console printed a value column before disclaiming it applied.\n\n#35's fix stopped one line short. Phase 1 creates `issue_age` and Phase 3 read\n`af.age`, so the documented model still failed immediately after the corrected\ncall — and looking up on a scalar age yields one rate with nothing for\ncumulative_survival() to accumulate. Phase 3 now derives attained age and the\ntest executes the whole three-phase shape rather than the single line that had\nbeen reported. Writing it surfaced a real gotcha, now documented: maximum_age\nsizes one grid from the youngest life, so a 55-year-old reaches attained age\n115 and the lookup raises.\n\nAlso: errors/constants.py carried a \"keep in sync\" comment naming an invariant\nnothing enforced, which is how it drifted; a test now asserts it against the\nLiteral. pyright on cli.py goes 6 errors to 0, ruff on tests/api 4 to 0.\n\nVerified: 2661 passed, 8 skipped, 5 xfailed, 1 xpassed; stubtest clean across\n263 modules; manifests regenerated with no drift.",
          "timestamp": "2026-07-29T17:19:04+12:00",
          "tree_id": "ff70a6817a9091f43e02033b2265ed37dc3b955a",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/0863a9ce7464d48d7566ddcd787257d40f98509b"
        },
        "date": 1785302914254,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.901,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.99,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.622,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 12.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.739,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 9.23,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.435,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2298.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 19.862,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 50.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 45.66,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.327,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4297.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.576,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 603.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 7.12,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.553,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4639.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 124.468,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 803.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.77,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "ab1081f7463237dbfbd4eca563452cc313cdc0c5",
          "message": "Lookup: a bare string is the value (VLOOKUP semantics) (#46)\n\n* fix(assumptions): name both remedies for a bare-string lookup key (#37)\n\n`tbl.lookup(product=\"annuity\", age=af.age)` routed the string to `pl.col(...)`,\nso it was read as a column name and failed with \"Column 'annuity' not found.\nDid you mean...\" — pointing away from the actual mistake, and listing the\nframe's columns as candidates, which points further away still.\n\nThe issue offered two options; this takes the second deliberately. Auto-wrapping\na bare string as a literal infers a meaning from a shape, which \"Sharp knives,\nno magic\" forbids, and would silently change behaviour for anyone legitimately\npassing a column name as a string. Strings keep their Polars meaning; the error\nnames both readings and lets the caller say which they meant.\n\nThe error also arrives earlier than planned. Any ColumnProxy among the\ndimension values carries its parent frame, so the bare strings can be checked\nagainst the real schema at the lookup() call site rather than several lazy\nsteps later at collect(). With no proxy among the values there is no schema to\ncheck and the deferred error stands — no behaviour invented where there is no\ninformation to base it on.\n\nThe proxy check is duck-typed rather than an isinstance: ColumnProxy is\nannotation-only in this module and importing it at runtime would be circular.\nThat matches how the same function already recognises proxies a few lines down.\n\nVerified: 2652 passed, 8 skipped, 5 xfailed; ruff clean on both files; pyright\nunchanged from baseline (8 pre-existing errors in _api.py, none added).\n\n* feat(assumptions)!: a bare-string lookup key is the value, not a column (#37)\n\n`lookup(product=\"annuity\", age=af.age)` read the string as a COLUMN name\n(Polars convention), failed with \"Column 'annuity' not found\", and the only\nway to express the value was pl.lit(\"annuity\") — Polars leaking into the most\nordinary actuarial operation there is. VLOOKUP semantics are what an actuary\nmeans by that line, and the framework's own older design docs already wrote\nlookups that way (sex=\"M\", scalar_id=\"mort\").\n\nA bare string now means the value. Columns are referenced the gaspatchio way —\naf.product, af[\"product\"] — or pl.col(\"product\") for those who want Polars.\n\nThis replaces the targeted-error approach from the previous commit, and\ndeletes it: with no bare-string-as-column path there is no eager schema check,\nso its cross-frame false positive and its wrong-diagnosis-before-dimension-\nvalidation orderings (both found in review) cease to exist rather than\nneeding fixes, and string values travel as data rather than being interpolated\ninto suggested code.\n\nBREAKING, but safely so: a caller who relied on string-as-column now gets a\nlookup MISS, and since #24 misses raise by default naming the key that missed.\nThe old behaviour failed loudly too — it just blamed the wrong thing. The two\ninternal tests that used string-as-column only asserted isinstance(expr,\npl.Expr) and still pass.\n\nVerified: 256 assumption tests pass, including the #17/#22/#30 regression\nsuites on this same code path.\n\n* docs: bare-string lookup keys are values — state it in the always-loaded contract (#37)",
          "timestamp": "2026-07-30T23:15:02+12:00",
          "tree_id": "f0bc4329dfc18946ab686758027beb632b24b961",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/ab1081f7463237dbfbd4eca563452cc313cdc0c5"
        },
        "date": 1785410647647,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.898,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.002,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.674,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 11.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.826,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 8.64,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.44,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2272.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.317,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 46.17,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.353,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4249.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.991,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 588.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 7.22,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.867,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4573.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 124.169,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 805.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.68,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "79e54aed7c9cf11b3eee16b3cbde0f6806c9841e",
          "message": "Projection: materialise the month period index — and only month (#47)\n\n* feat(projection): materialise the month and proj_year period index (#36)\n\nprojection.set() materialised no period index, yet shipped examples used\naf.month as though one existed. Deriving it by hand invited an off-by-one:\nt_years() returns n_periods + 1 values while year_fractions() returns\nn_periods, which is Gotcha #2 wearing a different hat.\n\n`month` is elapsed WHOLE MONTHS from the projection start, computed from the\nboundary dates rather than a periods-to-months multiple. The multiple only\nexists for month-aligned frequencies — the codebase's own _MONTHS_PER_PERIOD\nis annotated \"only meaningful for monthly-aligned frequencies\" — and a column\ncalled `month` that counted weeks would be its own trap. Dates make it exact\nat all six frequencies; the weekly test is what pins that.\n\n`proj_year` is month // 12. `year` was rejected: model points routinely carry\na calendar year, ref/05-dsl-polars-wrapper uses af[\"year\"] for exactly that,\nand Gotcha #7 already names proj_year vs year as a cause of silently-wrong\nstress scenarios. A framework-owned `year` would make a documented trap fire\nmore often, which is not a fix.\n\nBoth columns are length n_periods + 1, aligned with t_years(), so the\ndocumented maturity idiom reaches the final boundary — asserted rather than\nassumed. On per-policy timelines they are jagged with the schedule rather than\npadded to the longest-lived policy.\n\nA collision raises rather than overwriting. The first version of that guard\nwas wrong and the suite caught it: re-calling set() is supported and tested\n(test_recall_replaces_projection), and it tripped over the index the previous\ncall had stamped. The guard protects the user's columns, not ours — once a\nprojection exists the index is ours to replace, because a user-supplied\n`month` could not have survived the first call.\n\nThe AGENTS.md quickstart drops to `af.issue_age + af.proj_year` from\n`(af.issue_age + af.projection.t_years()).floor()`, and attained_age stays\nInt64 instead of routing through floats.\n\nVerified: 2673 passed, 8 skipped, 5 xfailed; 125 skill guards; manifests no\ndrift; pyright back to baseline (10 pre-existing, none added); ruff at the\nfile's pre-existing single error.\n\n* feat(projection)!: month only — no proj_year; stamp it only where honest (#36)\n\nReworks the previous commit after review found its proj_year both contradicted\nshipped guidance and could not be made right.\n\nResearch settled it. The framework already carries BOTH year conventions\nunder different names: every reconciled model computes duration = months // 12\n(0-based, lifelib's convention, table keys 0-14), while the model-building\nskill defines proj_year as BSCR-ordinal \"year 1\" via a ceiling — Excel's\nROUNDUP(t/12, 0). The two disagree at every anniversary boundary, and WHICH\none is correct for a stress shock depends on whether the model's rows are\nbeginning- or end-of-period anchored — the exact convention #42 just\ndocumented as a user choice. A framework-materialised proj_year therefore\nsilently picks the user's timing convention for them; under \"Sharp knives, no\nmagic\" that column must not exist. AGENTS.md now shows both one-line formulas\nand says why the framework stamps neither. Dropping it also halves the memory\ncost of the feature (~577 MB per Int64 column at 100K policies x 60y monthly).\n\n`month` survives, stamped only where the name is honest:\n\n- month-aligned frequencies only (1M/3M/6M/1Y). At 1W/1D the calendar-month\n  difference over-counts by up to a month — a daily grid from Jan 31 read\n  \"month 1\" after one day. The docstrings claiming exactness there were false\n  and are gone; sub-month grids get no fabricated index.\n- not on from_inception schedules, whose axis starts at each policy's own\n  inception: elapsed months there are policy DURATION, not projection time —\n  the Gotcha #7 conflation, and the axis scenarios/_aggregated.py already\n  refuses for calendar aggregation.\n- Int32 on both paths (was Int64 uniform / Int32 jagged — same API, two\n  dtypes, schema mismatch on concat).\n- a null per-policy horizon stamps an empty index, matching the null guard\n  num_proj_months already applies four lines above.\n\nThe collision guard now names both exits. A frame reconstructed from a\nprevious run's output (parquet reload, ActuarialFrame(af.collect())) carries\n`month` without a live projection, and we cannot tell that from a user's\ncalendar column — the old message told such users to rename the framework's\nown column, aliasing the period index into their model. It now offers rename\n(if yours) or drop (if from a previous run), and the round-trip is tested in\nboth directions. The guard deliberately covers only `month`: extending it to\nprojection_start_date/num_proj_months would make every reloaded-output\nre-projection raise, since those columns are always present in run output.\n\nset()'s public docstring — the gspio docs surface — now documents the stamped\ncolumns and the ValueError; the L1 tutorial comment asserting set() does not\nproduce `month` automatically was true when written and is corrected.\n\nVerified: 17 period-index tests including round-trip, weekly/daily skip,\nfrom_inception skip, null horizon, dtype, and the anniversary-disagreement\nmaths; 371 passed across accessors/rollforward/examples; ruff clean and\nformatted; pyright at baseline; manifests no drift.\n\n* docs(ref): record the #37 flip and the no-proj_year decision as spec amendments\n\n* fix(projection): collision guard fires only when month will be stamped\n\nWeekly, daily, and from_inception schedules never materialise the month\nindex, yet the collision check ran unconditionally — a frame carrying\nits own legitimate month column (a calendar month on the model points,\nsay) was told to rename a column nothing was going to touch. The guard\nprotects against silent overwrites; where there is no stamp there is\nnothing to overwrite, so projection.set() now leaves the column exactly\nalone on those axes. Meet you where you are: the user's column shape is\naccepted, refusal is reserved for genuine ambiguity.\n\nRegression tests verified to fail against the previous commit.\n\n* docs(projection): the ordinal year formula must not label month 0 as year 0\n\nThe documented one-liner `(af.month + 11) // 12` yields year 0 at the\nmonth-0 boundary, while the convention it documents (Excel ROUNDUP /\nBSCR-style ordinal) assigns the projection start to year 1 — a model\ncopying the line would have `policy_year == 1` logic skip the first row.\nThe doc now uses when/then so the month-0 choice is visible in the\nformula rather than hidden, and the test that pins the AGENTS.md\nformulas executes the ordinal line verbatim and asserts the boundary.",
          "timestamp": "2026-07-31T13:02:28+12:00",
          "tree_id": "894eb43650325832f033217d3d7a736be283e8b7",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/79e54aed7c9cf11b3eee16b3cbde0f6806c9841e"
        },
        "date": 1785460316511,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.921,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.964,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.195,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 41,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.865,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 30.08,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.439,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2277.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.23,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 46.08,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.347,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4260.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.95,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 590,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 7.22,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.853,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4576,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 124.188,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 805.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.68,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "e5a78c1d20883d12557812713c878eb1628343af",
          "message": "fix(curves)!: clamp log_linear extrapolation in rate space; make the extrapolation parameter live (#48)\n\n* fix(curves)!: clamp log_linear extrapolation in rate space and make the extrapolation parameter live\n\nlog_linear interpolates log-discount-factors, and outside the knot range\nthe kernel clamped the log-DF LEVEL. Holding a level constant stops the\ndiscount factor decaying: a flat 5% curve returned ~1.64% at 30y (a\n30-year cashflow carried at ~2.7x its true value), and below the first\nknot the same clamp read 5%@5y as 27.6% at t=1, diverging as t -> 0.\nThe extrapolation kwarg was declared, defaulted, serialised across the\nplugin boundary — and read by nothing.\n\nNow \"flat\" (the default) holds the boundary knot's spot rate in both\ndirections, matching what flat has always meant for linear/pchip whose\nknots ARE rates. \"forward\" extends the last segment's forward rate, the\nmarket-consistent choice for long-tail discounting; it requires\nlog_linear, and rate-space methods reject it rather than ignoring it.\nUnknown modes error at Curve construction, not at collect().\n\nThe eager Python path (log_linear_spot) had the identical defect and is\nfixed with the identical arithmetic; parity between the two paths is\nasserted across tenors and modes. canonical_form() includes\nextrapolation only when non-default, so every existing curve keeps its\nsource_sha() while a \"forward\" curve stamps differently — audit by\ndefault, without invalidating shas that predate the parameter working.\n\nBREAKING: models discounting beyond the last knot (or before the first)\nwith a log_linear curve produced overstated present values; re-run\nreconciliations after upgrading. See CHANGELOG.\n\n* fix(curves): preserve extrapolation through shifts; validate on every construction path\n\nTwo review findings, both real. The shift helpers rebuilt curves with a\nhand-written field list that omitted extrapolation (and parametric), so\na parallel- or key-rate-shifted \"forward\" curve silently became \"flat\"\n— the stressed valuation flattened its long tail while the base run\nstayed correct, which is precisely the silent divergence #31 exists to\nkill. They now rebuild with dataclasses.replace, which carries every\nfield by construction, present and future.\n\nValidation moves from the from_zero_rates call site into __post_init__:\nclassmethods, direct Curve(...) construction, and replace() all funnel\nthrough it, so an invalid interpolation/extrapolation pair can no\nlonger produce a live curve that fails (or silently evaluates flat)\nonly at collect time.\n\nRegression tests verified to fail against the previous commit.",
          "timestamp": "2026-07-31T13:16:11+12:00",
          "tree_id": "7aac2aea156cdcda930b35ac08027ee350b0d402",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/e5a78c1d20883d12557812713c878eb1628343af"
        },
        "date": 1785461147012,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.885,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.868,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.178,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 44.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 6.056,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 34.02,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.436,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2293.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.105,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 46.11,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.327,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4297.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.984,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 588.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 7.3,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.63,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4623.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 125.202,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 798.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.79,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "ac747daec774a4fbaa292cd03c716d9afe826d00",
          "message": "Errors: attribute collect-time failures to the assigned column (#49)\n\n* feat(errors): name the offending column in collect-time failures (#39)\n\nA lazy chain failing at collect() surfaced the raw Polars error — e.g.\n\"ShapeError: list lengths differed at index 0: 6 != 3\" — with no clue\nwhich assigned column produced it: a long hunt in a 50-column model.\nThe bisect-replay machinery to attribute it (ErrorBoundaryFinder) has\nexisted since #18, but the graph it replays was only recorded under\ntraced debug runs, so in every normal run it had nothing to work with.\n\nEvery assignment is now recorded as a bare (name, expr) tuple — no\nstack inspection, unlike the traced path, because the setter is the\nmodel-build hot path. When a ShapeError, InvalidOperationError or\nSchemaError reaches the collect() boundary, the recorded assignments\nreplay against the pristine pre-assignment baseline until one\nreproduces the error class; the message then ends with the column name\nand its defining expression. Audit by default: the lineage the\nprinciples promise now reaches the error path.\n\nThe fallback contract is the safety property: on ANY ambiguity — empty\ngraph, replay that does not reproduce, failure inside the replay — the\noriginal error passes through byte-for-byte. A wrong column name costs\nmore than no column name. Structural operations (filter/join/select/\nrename/drop/sort) are not recorded, so they restart the recording\nwindow rather than risk replaying against a stale baseline.\n\ncalc-graph export ignores the bare tuples (no metadata) and still\ndemands a debug-mode run; two tests that asserted \"non-traced graphs\nstay empty\" now assert the property they actually protected — no\nTracedOperation metadata capture outside tracing.\n\n* fix(errors): harden collect-time attribution against fifteen review findings\n\nA full adversarial review of the #39 commit surfaced fifteen defects, six\nempirically reproduced. The worst was a regression of the most common\nerror path: the always-populated graph routed ordinary missing-column\nerrors into the enhanced compilation path, whose builder crashed on the\nbare tuples and re-raised the RAW Polars error — losing the friendly\ndid-you-mean panel for a simple misspelling. The compilation path now\nrequires TracedOperation records, and tuple-only graphs keep the basic\nformatting they always had.\n\nSoundness — the \"wrong name costs more than no name\" contract:\n- Traced graphs survive structural ops (calc-graph export needs them,\n  even after the decorator restores tracing off) but are marked UNSOUND;\n  both attribution and the enhanced replay refuse a graph whose baseline\n  no longer matches the live plan.\n- Multi-expression with_columns batches restart the window: every\n  expression sees the pre-batch frame live, but replay is sequential,\n  so a sibling-shadowing batch could blame a healthy column.\n- The exact-failure scan starts strictly after the known-good prefix;\n  it used to start one op early and double-apply, blaming a valid\n  self-referential dtype-changing assignment for another column's error.\n- Attribution requires the replayed error's leading message to match the\n  original, not just its class — no more pairing column A's name with\n  column B's error text.\n- Rollforward hidden-column injection is recorded (non-traced) or marks\n  the window unsound (traced) instead of silently desynchronising it.\n- Tuples are recorded AFTER the successful apply — a rejected expression\n  leaves no phantom op.\n\nCost and lifecycle:\n- Replay baselines are row-capped: diagnosis stays fast at scale, and an\n  error past the cap yields no attribution rather than a slow one.\n- A successful collect() closes the window, bounding graph growth on\n  long-lived frames and scoping replay to ops since the last success.\n- Plan logging under show_query_plan fires only for traced records,\n  restoring the pre-#39 optimize-mode behaviour.\n- AF_ERROR_MODE=off/basic disables attribution even on debug frames;\n  already-formatted exceptions are never decorated twice.\n\nCoverage:\n- run_to_parquet / run_aggregated route batch-collect failures through\n  the boundary, so the reported at-scale pain case gets the column name.\n- calc-graph export no longer misclassifies tuple-recorded columns as\n  raw model-point inputs.\n- util/__init__.pyi gains get_error_mode/set_error_mode, clearing two\n  pre-existing stubtest errors.\n\nEight new regression tests, one per reproduced finding class.",
          "timestamp": "2026-07-31T13:49:26+12:00",
          "tree_id": "b02ad59b0b73edad9176edd2a175b1d66e2fcf66",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/ac747daec774a4fbaa292cd03c716d9afe826d00"
        },
        "date": 1785463102548,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.852,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.817,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.176,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 45.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 6.005,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 34.12,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.431,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2320.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 19.727,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 50.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 45.77,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.331,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4290,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.399,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 609.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 7.04,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.662,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4616.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 121.709,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 821.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.62,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "f2798f944a917802b31bef561bdbc8cdeae284c9",
          "message": "release: v0.6.0 — silent wrong numbers become loud errors (#50)\n\n* docs(changelog): record the full batch since v0.5.3 — every shipped fix has an entry\n\nOnly #14, #48 and #49 wrote CHANGELOG entries as they merged; the other\nthirteen commits since v0.5.3 — the audit/field-report P0 runs (#16–#19,\n#32) and the triage batch (#44–#47) — shipped without a record. Release\nnotes derive from this file, so the gap had to close before tagging.\n\nAdds Breaking entries for on_missing=\"raise\" (#24), varying-rate\nprospective_value (#28), the bare-string lookup flip (#37) and the month\nperiod index (#36) alongside the existing #31; Fixed entries for\n#21–#23, #25–#27, #29, #30, #38, #40; and Documentation, Infrastructure\nand Security sections. Every entry names its issue and every breaking\nentry carries an Action line, per the release-notes policy from #34.\n\n* release: v0.6.0",
          "timestamp": "2026-07-31T14:34:48+12:00",
          "tree_id": "6cfa274dc2633fdc6798b3e65e4a0e983d4a4704",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/f2798f944a917802b31bef561bdbc8cdeae284c9"
        },
        "date": 1785465848330,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.887,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.503,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.231,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 34.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.85,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 25.32,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.447,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2237.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.583,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 48.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 46.05,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.449,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4083.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.96,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 589.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.93,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 22.865,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4373.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 118.174,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 846.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.17,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "eff3bbd7a86499d2be370fa8d702df7504a15ed9",
          "message": "ci: dispatch a RAG rebuild to gaspatchio-mix when bindings change on main (#51)\n\n* ci: dispatch a RAG rebuild to gaspatchio-mix when bindings change on main\n\nThe gspio docs/knowledge index only rebuilt when the docs repo pushed;\ncore docstring changes never refreshed it, so the retrieval surface —\nLLM-shaped from the inside out is the principle at stake — served stale\nanswers between docs releases. Mirrors the docs repo's trigger workflow.\nGated on the RAG_DISPATCH_ENABLED variable so the job skips (rather than\nfails) until the MIX_DISPATCH_PAT secret exists.\n\n* ci: pin repository-dispatch to a full commit SHA\n\nThe step hands MIX_DISPATCH_PAT (contents read/write on\nopioinc/gaspatchio-mix) to the action, so a retargeted mutable tag could\nexfiltrate it. Pinning to the reviewed v4.0.1 commit matches how the other\ncredential-touching steps (pypi-publish, sbom-action) are already pinned.\n\nRaised by Greptile on #51.",
          "timestamp": "2026-08-01T11:11:08+12:00",
          "tree_id": "8f9c0de4294b4442b40bc357225d60bf299a969f",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/eff3bbd7a86499d2be370fa8d702df7504a15ed9"
        },
        "date": 1785540053823,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 2.091,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.652,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.245,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 32.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 6.418,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 26.2,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.464,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2155.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 22.28,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 44.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 48.02,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.489,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4017.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 17.716,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 564.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 7.12,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 22.94,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4359.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 121.404,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 823.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.29,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "7d426cb710d04ec83a2563f546414b6d3ea0ce0a",
          "message": "Precision/correctness audits: prospective_value boundaries, rollforward chunk invariance (+ kernel fix), lookup streaming sweep (#55)",
          "timestamp": "2026-08-02T08:15:04+12:00",
          "tree_id": "eb5c068a6d4eabef04b7ce01dc30b74ffafbd179",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/7d426cb710d04ec83a2563f546414b6d3ea0ce0a"
        },
        "date": 1785615860263,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.962,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.136,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.244,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 32.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.804,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 23.79,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.443,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2257.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.09,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 45.35,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.447,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4086.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.506,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 605.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.75,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 22.921,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4362.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 118.335,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 845.1,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.16,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "8867b66ac2f6c7d1999960d614ec9628f4bacd52",
          "message": "String outputs on the list-broadcast when() path + broadcast_to_periods() (GSP-110) (#56)",
          "timestamp": "2026-08-02T08:45:33+12:00",
          "tree_id": "ff15490624e77256faeb9c60872ba34850e022fb",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/8867b66ac2f6c7d1999960d614ec9628f4bacd52"
        },
        "date": 1785617726816,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.935,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.377,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.229,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 34.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.917,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 25.84,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.444,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2252.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.946,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 47.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 47.18,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.453,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4076.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.991,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 588.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.93,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 22.659,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4413.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 120.172,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 832.1,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.3,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "6487cea894cc04e942556c716fd678b8a9147b19",
          "message": "release: v0.7.0 — book shapes are declared, and conditionals speak strings (#57)",
          "timestamp": "2026-08-02T09:22:50+12:00",
          "tree_id": "49369f9e567c54ab72901163229492273a754257",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/6487cea894cc04e942556c716fd678b8a9147b19"
        },
        "date": 1785619930997,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 2.007,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.483,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.238,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 33.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.965,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 25.06,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.446,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2242.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.59,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 48.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 46.17,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.432,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4111.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.493,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 606.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.78,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 22.611,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4422.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 117.371,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 852,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.19,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "5fbf6bb863062eeb502644c917716c01bcf12912",
          "message": "fix(errors): attribute plan-lowering panics through the collect boundary (#54) (#59)\n\nA schema mismatch inside a when().then() branch fails during IR plan\nlowering, where polars panics ('no valid schema can be derived') instead\nof raising a typed error. pyo3 surfaces that as PanicException — a\nBaseException subclass — which sailed past both 'except Exception' at the\ncollect()/profile() boundary and the #39 attribution gate, reaching the\nmodel author as a bare Rust panic naming nothing. In the field this cost\na statement-level bisect of a ~500-line Solvency II model to localise one\nbad assignment.\n\nThe boundary now converts that panic into a catchable SchemaError\ncarrying the standard attribution block (failing column + defining\nexpression), chained to the original panic:\n\n- is_plan_lowering_panic() matches the panic narrowly (type name +\n  message) — pyo3_runtime is a synthetic module, so no import.\n- The replay probes catch BaseException, guarded so anything that is\n  neither an Exception nor this panic (interrupts, foreign panics)\n  re-raises immediately.\n- attribute_collect_failure() admits the panic alongside the existing\n  attributable error classes; replay matches it by class + leading\n  message like any other failure.\n- _handle_plan_lowering_panic() converts only when attribution succeeds;\n  an unattributed panic passes through untouched per the fallback\n  contract (never rewrite an error into something that merely looks\n  diagnosed).\n\nLLM-shaped from the inside out: plan-lowering panics were exactly the\nfailures that needed the named-column contract most, and the only ones\nthat bypassed it. Tests use raw pl.Expr branches so the repro stays\nfailing after #53 fixes proxy-built expressions.",
          "timestamp": "2026-08-02T18:14:03+12:00",
          "tree_id": "1d3a5ad0a7eab23bb4e246fe10e6ba4355a715e0",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/5fbf6bb863062eeb502644c917716c01bcf12912"
        },
        "date": 1785651826412,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 2.017,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.527,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.217,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 36.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 6.136,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 28.28,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.463,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2159.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 21.727,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 46,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 46.93,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.48,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4032.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 17.66,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 566.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 7.12,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 22.562,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4432.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 122.021,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 819.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.41,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "45f40180e80b0fbfeee33d10075cd2f8fd40c78b",
          "message": "chore(deps): bump event-listener 5.4.1 -> 5.4.2 (RUSTSEC-2026-0221) (#58)\n\nTransitive via polars-stream -> async-channel. Affected versions\nunconditionally implement Send/Sync for the listener! macro's StackSlot,\nletting a !Send tag set via Event::with_tag cross threads — a data race\nin safe code. Practical exposure here is nil (async-channel uses untagged\nevents), but the advisory fails every push-to-main osv scan with\n--fail-on-vuln, so main has scanned red since 2026-08-01. Patch-level\ndrop-in; no other packages move.",
          "timestamp": "2026-08-02T18:51:46+12:00",
          "tree_id": "de7e8d0aa7db775a40f160594393d3142442bd81",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/45f40180e80b0fbfeee33d10075cd2f8fd40c78b"
        },
        "date": 1785653979855,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 4.575,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 4.489,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.145,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 55.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.657,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 39.01,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.302,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3311.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 16.908,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 59.1,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 55.99,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.538,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 6502,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 13.903,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 719.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 9.04,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 14.182,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 7051.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 102.993,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 970.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 7.26,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "b63d7c1ab442e1bfac82cf0e912438aabf94e0f6",
          "message": "fix(column): make scalar/list broadcast order-independent for + and - (#53) (#60)\n\npolars broadcasts a scalar into list arithmetic only when the scalar side\nis a leaf (bare column or literal) — a compound scalar expression\n(col * col) against a list operand fails supertype derivation, and only\nfor add/sub (mul/div/floordiv/mod broadcast fine). The failing boundary\nis erratic at the raw level: (a*b) + col_list fails while col_scalar +\ncol_list works, and even col_list + (a*b) fails while (a*col_list) +\n(a*b) works. So the natural actuarial shape\nAnnPrem*ExpsPerPrem + (SA*ExpsPerSA + ExpsPol)*InflFactor lived or died\non operand order — three instances found in the wild during the v0.6.0\nfield test, all 'fixed' by flipping operands.\n\nThe dispatch layer now compensates, shape-driven rather than replicating\npolars' quirk boundary: when one operand of +/- is a compound scalar\n(ExpressionProxy with scalar shape) and the other is list-shaped, the\ncompound side is pre-broadcast with repeat_by to the list side's per-row\nlengths (jagged-safe) and the op executes as native list-list\narithmetic. Bare columns, literals, and the working operators keep their\nexisting native plans; unknown shapes are left alone rather than\nguessed.\n\nMeet you where you are: the formula as written in the spec is the\nformula in the code — requiring an operand-ordering rule to make +\ncommute broke that. Sharp knives: the previous behaviour was not a\nprincipled refusal (the same expression worked when mirrored).\n\n13 new tests pin order-independence for + and -, subtraction\nantisymmetry, untouched * and /, the when()-branch shape, and jagged\nper-row broadcasting. Full suite: 2,812 passed.",
          "timestamp": "2026-08-02T20:01:21+12:00",
          "tree_id": "17ef386f55253b8c0fb5a35900a983c86939e8f3",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/b63d7c1ab442e1bfac82cf0e912438aabf94e0f6"
        },
        "date": 1785658245181,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.954,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.031,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.591,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 13.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.768,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 9.76,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.456,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2193,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.241,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 44.39,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.498,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4003.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.182,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 618,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.48,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.415,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4270.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 116.809,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 856.1,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 4.99,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "6f57792bbf110519c8aa5f99d26a401196db4358",
          "message": "fix(scenarios): refuse scenario_id-carrying base tables in shocks-dict stacking (#52) (#61)\n\nstack_shocked_table stamps pl.lit(sid) over scenario_id on every\nbase_tables entry — a table already keyed by a scenario axis had its\noriginal scenarios silently collapsed onto one batch key. Before strict\ntable builds (#17) this last-write-won silently: the shipped scenarios\ndocs example printed 1714.28 (every scenario priced at the UP rate)\nwhere the true per-scenario answer is 1748.01. After #17 it became a\n'Duplicate key combination at source row N' error — loud, but far from\nthe cause and naming neither the table's existing scenario axis nor the\nfix.\n\nThe stacking boundary now raises upfront, naming the table, its existing\nscenario_id dimension, and both remedies: keep the table\nscenario-invariant and express per-scenario differences as shocks (the\nshocks-dict contract), or pass the scenario-keyed table through the\nid-list/drivers shapes, where base_tables reach the model untouched.\n\nSharp knives, no magic: refuse to run rather than silently fill in a\nfallback that looks right until the regulator asks. The docs side was\nhandled in opioinc/gaspatchio-docs#8; this is the core guard.\n\nFour new tests: the refusal, the message contract (table + axis + both\nremedies), the scenario-invariant happy path untouched, and the\nScenarioRun entry point surfacing the guard instead of the deep\nduplicate-key error. Full suite: 2,803 passed.",
          "timestamp": "2026-08-02T20:28:51+12:00",
          "tree_id": "ae68e2dd73c32b186f7cb2f4b9490d4964279442",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/6f57792bbf110519c8aa5f99d26a401196db4358"
        },
        "date": 1785659838019,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 6.262,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.133,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.182,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 44,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.471,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 30.06,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.321,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3115.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 17.642,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 56.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 54.96,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.666,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 6002.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 14.551,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 687.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 8.73,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 15.265,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6550.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 110.948,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 901.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 7.27,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "eaf8721925694f1148c4844f1f8d2e4a75f55406",
          "message": "release: v0.7.1 — addition commutes, and panics name their column (#62)\n\nThree fixes from the v0.6.0 field-test backlog, none breaking: scalar/\nlist broadcast is order-independent for + and - (#53), plan-lowering\npanics convert to attributed SchemaErrors at the collect boundary (#54),\nand a shocks-dict ScenarioRun refuses a base table that already carries\nscenario_id (#52). Plus the event-listener 5.4.2 lock bump clearing\nRUSTSEC-2026-0221 from the main-branch scan.\n\nVersion stamps in core/Cargo.toml, bindings/python/Cargo.toml,\nbindings/python/pyproject.toml; Cargo.lock and uv.lock regenerated\n(uv lock --check passes).",
          "timestamp": "2026-08-02T21:39:56+12:00",
          "tree_id": "b0dd349ad47f48f455e75c025d0527121f6ab11d",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/eaf8721925694f1148c4844f1f8d2e4a75f55406"
        },
        "date": 1785664154668,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.899,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.435,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.229,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 34.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.79,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 25.28,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.449,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2227.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.242,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 45.08,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.492,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4012.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.4,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 609.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.58,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.564,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4243.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 118.887,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 841.1,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.05,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "eaf8721925694f1148c4844f1f8d2e4a75f55406",
          "message": "release: v0.7.1 — addition commutes, and panics name their column (#62)\n\nThree fixes from the v0.6.0 field-test backlog, none breaking: scalar/\nlist broadcast is order-independent for + and - (#53), plan-lowering\npanics convert to attributed SchemaErrors at the collect boundary (#54),\nand a shocks-dict ScenarioRun refuses a base table that already carries\nscenario_id (#52). Plus the event-listener 5.4.2 lock bump clearing\nRUSTSEC-2026-0221 from the main-branch scan.\n\nVersion stamps in core/Cargo.toml, bindings/python/Cargo.toml,\nbindings/python/pyproject.toml; Cargo.lock and uv.lock regenerated\n(uv lock --check passes).",
          "timestamp": "2026-08-02T09:39:56Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/eaf8721925694f1148c4844f1f8d2e4a75f55406"
        },
        "date": 1785737889717,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.751,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.733,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.188,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 42.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.857,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 31.15,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.455,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2197.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 19.904,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 50.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 43.75,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.538,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3940.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.317,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 612.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.43,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.769,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4207.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 116.623,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 857.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 4.91,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "03df6ed7f6fa780a2a856572fbb8f74bbf52300f",
          "message": "fix(rollforward): broadcast scalar inputs; name the NAR timing convention on deduct_nar (#65)\n\n* fix(rollforward): accept scalar input columns and broadcast across periods\n\nA level death benefit or a flat charge rate is naturally one value per\npolicy, but every rollforward input had to be a List column, so callers\nhad to materialise n_periods identical copies of the same number. That is\nceremony with no meaning, and the error when they didn't (\"must be List\ndtype\") named the symptom rather than the fix.\n\nScalar (numeric, non-List) inputs are now broadcast across the period\naxis. List inputs are untouched, so existing plans produce bit-identical\nresults.\n\nThree sites inferred period counts from owned_slices[0], which with a\nscalar column registered first would read a horizon of 1 and reject every\npolicy: the row count, the uniform-schedule guard, and the per-row length\ncheck. All three now consider only genuine per-period lists, and a\nregression test registers the scalar column first to hold that.\n\nThe dtype is checked before casting rather than relying on the cast to\nfail: polars casts String to Float64 as nulls, so a string input would\notherwise have surfaced as \"null value not supported\" instead of naming\nthe real problem.\n\nServes Meet you where you are — accept the shape the assumption already\nhas, rather than making the user reshape it to suit the kernel.\n\n* feat(rollforward): name the NAR timing convention on deduct_nar\n\ndeduct_nar measured the net amount at risk where the charge was taken and\napplied no discount. That is one mainstream universal life convention. The\nother charges COI at the start of the period for a death benefit paid at\nthe end, so the amount at risk is measured against the accumulated balance\nand the charge is discounted back — and it was not expressible.\n\nThe two agree under constant rates and diverge once rates vary, silently:\nboth produce plausible account values and nothing errors. On a 5-year\nprojection at 3% credited the account values differ by 0.24% in year one\nand 0.74% by year five, widening throughout.\n\n    b[\"av\"].deduct_nar(coi_rate, death_benefit=face)   # unchanged default\n    b[\"av\"].deduct_nar(coi_rate, death_benefit=face,\n                       nar_timing=\"end_of_period\",\n                       coi_discount_rate=af[\"coi_disc\"],\n                       credited_rate=af[\"credited\"])\n\nUnder end_of_period the COI and the balance are mutually dependent, since\ndeducting the charge lowers the balance and so raises the amount at risk.\nThe kernel solves that in closed form rather than iterating:\n\n    NAR = (death_benefit - s*accum) / (1 - coi_rate*accum*v)\n\nnar_timing reuses beginning_of_period / end_of_period, the vocabulary\nprospective_value and cumulative_survival already use — this is the third\ntiming-sensitive method in the API and should not introduce a third\nvocabulary. The default is unchanged and bit-identical.\n\nThe rates are separate arguments rather than inferred from a neighbouring\ngrow(): the COI discount rate is its own product assumption, distinct from\nthe credited rate. Passing either without end_of_period raises rather than\nbeing silently ignored, and an unknown nar_timing names the valid options.\n\nNaming the convention also avoids an argument whose identity value would\nnot reproduce the default: an inferred discount of 1.0 gives the\nsimultaneous solve, not the beginning-of-period form, so \"pass 1.0\" and\n\"omit it\" would have disagreed.\n\nVerified against an external universal life workbook that uses the\nend-of-period convention: NAR matches its cached 497,761.78 to floating\npoint, COI and closing account value to within its own 2dp rounding.\n\nServes Sharp knives, no magic — the convention is visible at the call site\ninstead of folded into a rate — and Meet you where you are.\n\nRefs GSP-119, #64\n\n* fix(rollforward): refuse an end-of-period NAR without its rates\n\nBoth rate factors default to 1.0 in the kernel. Left to default under\nnar_timing=\"end_of_period\" they do not degrade gracefully — they produce the\nsimultaneous-solve convention, a third real convention this API deliberately\ndoes not expose. A forgotten argument therefore returned a different answer\nrather than an error, and a plausible one: the account value still looks like\nan account value.\n\nverify() already refused the mirror-image mistake (rates supplied with\nbeginning_of_period). This closes the asymmetry and names which rate is\nmissing rather than listing both.\n\nAlso admit a Boolean scalar input. The List path casts its inner values\nunconditionally, so a per-period condition mask already worked, while the\nscalar branch gated on is_numeric() — false for Boolean. A policy-level flag,\nsuch as a ratchet's `when=`, was accepted as a list of repeats and refused as\nthe single value it naturally is.\n\nAdds Python coverage for scalar broadcast, which had none: scalar-equals-\nrepeated-list for float, int and Boolean, the all-scalar case that has no List\ncolumn to read a horizon from, and the String refusal.\n\nBoth found by Greptile on #65.",
          "timestamp": "2026-08-05T16:46:05+12:00",
          "tree_id": "e25f97f9b3c8c726a1195627dfb6afd4c1e44e5c",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/03df6ed7f6fa780a2a856572fbb8f74bbf52300f"
        },
        "date": 1785905731295,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.785,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.852,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.229,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 34.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.84,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 25.5,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.442,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2262.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 19.644,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 50.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 44.44,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.409,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4151.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.617,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 601.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.9,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.352,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4683.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 124.812,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 801.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.85,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "705843f5ea20d3254ee4b9cde718ea1708b10c1e",
          "message": "feat(rollforward): add a Round op for models that round inside the recursion (#74)\n\n* fix(rollforward): accept scalar input columns and broadcast across periods\n\nA level death benefit or a flat charge rate is naturally one value per\npolicy, but every rollforward input had to be a List column, so callers\nhad to materialise n_periods identical copies of the same number. That is\nceremony with no meaning, and the error when they didn't (\"must be List\ndtype\") named the symptom rather than the fix.\n\nScalar (numeric, non-List) inputs are now broadcast across the period\naxis. List inputs are untouched, so existing plans produce bit-identical\nresults.\n\nThree sites inferred period counts from owned_slices[0], which with a\nscalar column registered first would read a horizon of 1 and reject every\npolicy: the row count, the uniform-schedule guard, and the per-row length\ncheck. All three now consider only genuine per-period lists, and a\nregression test registers the scalar column first to hold that.\n\nThe dtype is checked before casting rather than relying on the cast to\nfail: polars casts String to Float64 as nulls, so a string input would\notherwise have surfaced as \"null value not supported\" instead of naming\nthe real problem.\n\nServes Meet you where you are — accept the shape the assumption already\nhas, rather than making the user reshape it to suit the kernel.\n\n* feat(rollforward): name the NAR timing convention on deduct_nar\n\ndeduct_nar measured the net amount at risk where the charge was taken and\napplied no discount. That is one mainstream universal life convention. The\nother charges COI at the start of the period for a death benefit paid at\nthe end, so the amount at risk is measured against the accumulated balance\nand the charge is discounted back — and it was not expressible.\n\nThe two agree under constant rates and diverge once rates vary, silently:\nboth produce plausible account values and nothing errors. On a 5-year\nprojection at 3% credited the account values differ by 0.24% in year one\nand 0.74% by year five, widening throughout.\n\n    b[\"av\"].deduct_nar(coi_rate, death_benefit=face)   # unchanged default\n    b[\"av\"].deduct_nar(coi_rate, death_benefit=face,\n                       nar_timing=\"end_of_period\",\n                       coi_discount_rate=af[\"coi_disc\"],\n                       credited_rate=af[\"credited\"])\n\nUnder end_of_period the COI and the balance are mutually dependent, since\ndeducting the charge lowers the balance and so raises the amount at risk.\nThe kernel solves that in closed form rather than iterating:\n\n    NAR = (death_benefit - s*accum) / (1 - coi_rate*accum*v)\n\nnar_timing reuses beginning_of_period / end_of_period, the vocabulary\nprospective_value and cumulative_survival already use — this is the third\ntiming-sensitive method in the API and should not introduce a third\nvocabulary. The default is unchanged and bit-identical.\n\nThe rates are separate arguments rather than inferred from a neighbouring\ngrow(): the COI discount rate is its own product assumption, distinct from\nthe credited rate. Passing either without end_of_period raises rather than\nbeing silently ignored, and an unknown nar_timing names the valid options.\n\nNaming the convention also avoids an argument whose identity value would\nnot reproduce the default: an inferred discount of 1.0 gives the\nsimultaneous solve, not the beginning-of-period form, so \"pass 1.0\" and\n\"omit it\" would have disagreed.\n\nVerified against an external universal life workbook that uses the\nend-of-period convention: NAR matches its cached 497,761.78 to floating\npoint, COI and closing account value to within its own 2dp rounding.\n\nServes Sharp knives, no magic — the convention is visible at the call site\ninstead of folded into a rate — and Meet you where you are.\n\nRefs GSP-119, #64\n\n* fix(rollforward): refuse an end-of-period NAR without its rates\n\nBoth rate factors default to 1.0 in the kernel. Left to default under\nnar_timing=\"end_of_period\" they do not degrade gracefully — they produce the\nsimultaneous-solve convention, a third real convention this API deliberately\ndoes not expose. A forgotten argument therefore returned a different answer\nrather than an error, and a plausible one: the account value still looks like\nan account value.\n\nverify() already refused the mirror-image mistake (rates supplied with\nbeginning_of_period). This closes the asymmetry and names which rate is\nmissing rather than listing both.\n\nAlso admit a Boolean scalar input. The List path casts its inner values\nunconditionally, so a per-period condition mask already worked, while the\nscalar branch gated on is_numeric() — false for Boolean. A policy-level flag,\nsuch as a ratchet's `when=`, was accepted as a list of repeats and refused as\nthe single value it naturally is.\n\nAdds Python coverage for scalar broadcast, which had none: scalar-equals-\nrepeated-list for float, int and Boolean, the all-scalar case that has no List\ncolumn to read a horizon from, and the String refusal.\n\nBoth found by Greptile on #65.\n\n* feat(rollforward): add a Round op for models that round inside the recursion\n\nSpreadsheet source models round to cents at every step, and that rounded\nbalance opens the next period. Rounding only the final answer is a\ndifferent calculation: the difference is invisible early and material\nlate. Converting a universal life workbook, the account value drifted\n0.0023 in year 1 and 0.215 by year 55 -- monotonically, because each\nperiod's rounding fed the next.\n\n    b[\"av\"].deduct_nar(...)\n    b[\"av\"].round(2)          # the workbook rounds the COI here\n    b[\"av\"].grow(rate)\n    b[\"av\"].round(2)          # ...and the interest credited here\n\nWith the op in place that workbook ties out to 1.7e-15 on the closing\naccount value across all 56 live years, against 2.0e-05 without it.\n\nRounds half away from zero -- Excel's ROUND, which is also what Rust's\nf64::round() does -- not banker's rounding. The op exists to reproduce\nspreadsheets, so the tie-breaking rule is load-bearing rather than a\ndetail: the same workbook's year-6 surrender charge is exactly 7,558.485,\nwhich banker's rounding sends to 7,558.48 and Excel to 7,558.49.\nA test pins the divergence so the choice cannot be quietly reversed.\n\nWhere the running balance is already an exact multiple of the rounding\nunit, rounding the state is equivalent to rounding the charge just\napplied to it -- which is what makes this able to stand in for a\nROUND() wrapped around an individual term.\n\nRefs GSP-119\n\n* fix(rollforward): keep Round from overflowing a huge finite state\n\nRounding scales by 10^decimals before calling round(). Above roughly 1e306\nthat multiply overflows, so a representable balance became infinity and\npoisoned every later period — silently, since the op already skipped\nnon-finite values and this one was finite on the way in.\n\nGuard on the scaled value rather than the input. A state that large has no\ndecimal places left to round to anyway, f64 having run out of precision well\nbefore, so passing it through unchanged is both safe and correct.\n\nFound by Greptile on #74.",
          "timestamp": "2026-08-05T17:56:02+12:00",
          "tree_id": "310a0363a8df7d58a7b4a1a5f412ec2301921643",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/705843f5ea20d3254ee4b9cde718ea1708b10c1e"
        },
        "date": 1785909948210,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.962,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.327,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.249,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 32.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 6.154,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 24.71,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.464,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2155.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.753,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 48.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 44.73,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.552,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3918.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.956,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 589.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.64,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.628,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4232.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 121.215,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 825,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.13,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "960b645f7eedf9d05a15c41b63b1d8a88c70f7de",
          "message": "docs(skills): add a spreadsheet-to-gaspatchio translation reference (#76)\n\n* docs(skills): add a spreadsheet-to-gaspatchio translation reference\n\nDiscovery's step 0 runs `gspio describe` on data files, which does not\napply to a workbook, and its own red-flag table says Excel models must be\n\"mapped first\" without offering any means to map them. This fills that\ngap.\n\nThe reference covers what a workbook's structure implies about the model\nyou should write. Its value is the third column of the translation table:\nevery row names the failure that is silent. These are conversions that\nproduce a model which runs and is wrong, not one that fails.\n\n  - SCC members that read as plain schedule lookups but sit inside the\n    recursion because of an IF(prior > 0, ...) lapse gate. Written as\n    closed-form columns they are correct until the policy lapses, and\n    most test policies never do.\n  - Three COI timing conventions, not two, which agree under constant\n    rates -- so the error survives every test built on flat assumptions.\n  - ROUND() inside a recursion versus after it: monotonic drift that\n    reads as a formula error and is not.\n  - Approximate-match VLOOKUP silently reusing the last row past a\n    table's end, where our exact-match lookup raises instead.\n\nIt also makes \"closed-form by default\" mechanical rather than a\njudgement call: every strongly-connected component of size > 1 is a\nrollforward state, everything else is closed-form. That is a query\nagainst the binding graph, not an opinion.\n\nDeliberately does not duplicate the xl-marinade skill, which owns the CLI\nand query surface. This covers only what to do with the results, so the\ntwo compose instead of competing for the same routing.\n\nAdds a red-flag row for reading only the first data row: formula_pattern\nreports the dominant pattern, and spreadsheets routinely special-case\nrow 1 -- which is exactly where a lapse gate hides.\n\nWritten from converting a universal life workbook end to end; every entry\nis a mistake that was available to make.\n\n* docs(skills): recalculate the workbook rather than reimplementing it\n\nThe reference told you to treat a workbook's cached outputs as the gold\nstandard, which is right but incomplete: cached values only cover the one set\nof inputs the file happens to be saved with. Branches that never fire on\nthose inputs — a corridor test, a guarantee, a mass-lapse trigger — have no\nreference at all, and that is exactly where conversion bugs hide.\n\nFormula engines (formulas, pycel) evaluate a workbook's real formula text, so\nan input can be changed and a genuine reference read back. Adds the three\nrules that make the result trustworthy: validate the engine against the\ncached values before believing it, exploit the fact that schedules are\nusually one hardcoded cell with the rest cascading, and build the\ncounterfactual by editing the workbook's formula to match the model's\nbehaviour so both halves of the comparison come from the workbook.\n\nAlso names the trap directly, because it fails silently: openpyxl and\nxlsxwriter write formula strings and never evaluate them, so a workbook\nedited with either comes back holding the formula and no value.\n\nFound doing this for real — see gaspatchio#77, where the corridor failure is\ndemonstrated by the workbook computing it with one formula changed.",
          "timestamp": "2026-08-05T18:10:15+12:00",
          "tree_id": "bfd6c3e82a0d8d8bec516cea9dbc9e94d6c3ed0f",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/960b645f7eedf9d05a15c41b63b1d8a88c70f7de"
        },
        "date": 1785910784677,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 2.6,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 3.344,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.257,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 31.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 6.415,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 24.96,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.381,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2624.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.055,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 52.64,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.955,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5115.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.421,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 609,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 8.4,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 17.637,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 5669.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 129.626,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 771.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 7.35,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "5545217550d0c6b5837a9862e79c7a5971fe3980",
          "message": "feat(rollforward): corridor test on deduct_nar, and refuse a negative NAR (#78)\n\ndeduct_nar measured the amount at risk as death_benefit - account_value.\nOnce a well-funded policy's account value outgrew its face amount that went\nnegative, which made the COI a credit to the account, which enlarged the\naccount, which made the amount at risk more negative. Nothing bounded it. On\na constructed universal life policy the final account value came out 166x too\nlarge, silently, with the correct and incorrect runs agreeing exactly for the\nfirst 49 years.\n\nTwo changes, either of which alone would stop the runaway.\n\ncorridor_factor= adds the regulatory corridor test that real universal life\nproducts carry — IRC section 7702's cash-value-accumulation test and its\nequivalents. The death benefit is at least y times the account value, so the\namount at risk is MAX(NARf, NARc). The corridor branch solves its own\ncircularity and the sign in its denominator is flipped, which is the whole\npoint: under a fixed benefit, charging the COI widens the gap to a fixed\ntarget, so the branch is self-reinforcing; under a proportional benefit it\nshrinks the benefit too, so the branch is self-limiting. As y decays to 1.0\nat advanced ages NARc goes to zero, and that is what caps a well-funded\npolicy. Applies to both timing conventions.\n\nA negative amount at risk is now refused outright rather than returned. It is\nnot a meaningful actuarial quantity, and the error names the period, both\nfigures, and the argument that fixes it. Passing corridor_factor=1.0 is the\nexplicit way to ask for \"floor the amount at risk at zero\", since\nDB = MAX(face, 1.0 * AV) is exactly that.\n\nChose one argument on the existing op over general state-dependent death\nbenefits. The general form is the more principled abstraction and would also\ncover increasing-benefit designs, but it needs expressions over running state\nin the IR, where Op arguments must currently be bare column references. The\none product that might have motivated it does not: a Type B (increasing)\nbenefit gives NAR = face, a constant with no circularity, already expressible\nas a precomputed subtract.\n\nCloses #77. GSP-126.",
          "timestamp": "2026-08-05T18:48:43+12:00",
          "tree_id": "b6c8fd068efa69e097fef66baa0764b93c7d7c4d",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/5545217550d0c6b5837a9862e79c7a5971fe3980"
        },
        "date": 1785913125689,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 2.056,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.579,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.241,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 33.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 6.12,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 25.39,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.47,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2127.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 22.072,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 45.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 46.96,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.565,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3898.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 17.229,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 580.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.72,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.783,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4204.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 120.441,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 830.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.06,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "0783b17d8de91bb609e39facb4af4d9f5ee290ec",
          "message": "docs(skills): gotcha #4 said af.month doesn't exist — it does (#79)",
          "timestamp": "2026-08-08T09:08:47+12:00",
          "tree_id": "cb06abc5117f274fc966c2ee17f1f13d39b0d03a",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/0783b17d8de91bb609e39facb4af4d9f5ee290ec"
        },
        "date": 1786137475421,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.864,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.935,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.212,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 37.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 6.172,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 29.11,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.451,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2217.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 19.673,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 50.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 43.62,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.432,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4111.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.372,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 610.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.73,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 22.671,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4410.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 121.114,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 825.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.34,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "239c92c7f5beec9d340de6aefee4d46a0028ebe3",
          "message": "docs: make CONTRIBUTING canonical, add code of conduct and PR template (#87)\n\n* chore(gitignore): ignore .claude/worktrees/\n\nAgent worktrees under .claude/worktrees/ carry a full bindings/python/.venv.\nOne stale worktree left 6.7 GB untracked at the repo root — 21,727 vendored\nfiles that break `reuse lint` locally and sit one `git add .` away from being\ncommitted. CI never catches this because it checks out clean.\n\nxl-marinade already ignores this path; gaspatchio ignored three other .claude\npaths but not this one.\n\n* docs: make CONTRIBUTING canonical, add code of conduct and PR template\n\nContribution rules lived only in AGENTS.md, which coding agents read and human\ncontributors never see. GitHub surfaces CONTRIBUTING.md as a banner when someone\nopens an issue or a PR, and counts it in community standards — that is where the\nrules belong.\n\nCONTRIBUTING.md is now canonical for humans and agents alike: branch-vs-fork\nguidance (including which workflows fork PRs cannot run, since evals.yml and\ntrigger-rag-rebuild.yml need real secrets), the bindings/python working-directory\nrule, signing setup for the signed-commits ruleset now active on main, the\nissue-title convention, PR scope, and the merge policy. AGENTS.md keeps only what\ndiffers when there is no human in the loop and points at it.\n\nAdds the Contributor Covenant 2.1 and a PR template that asks which principle a\nchange serves and which it strains, and — for anything moving a projected number —\nbefore/after on a reproducible model point with the timing convention stated,\nsince constant rates hide that class of error entirely.\n\nCloses the CONTRIBUTING, CODE_OF_CONDUCT and pull_request_template gaps in\nGitHub's community standards checklist.\n\n* docs: regenerate copilot-instructions after the AGENTS.md change\n\n.github/copilot-instructions.md is generated from AGENTS.md by\nscripts/gen_skill_manifests.py, and tests/skills/test_skill_manifests.py asserts\nthe two stay in sync. The previous commit edited the source without regenerating.\n\n* docs: correct the signing guidance — squash does not sidestep the rule\n\nThe claim that unsigned commits need no rewrite because a squash merge produces a\nsingle signed commit is wrong, and was proven wrong on gaspatchio/xl-marinade#3:\n`gh pr merge --squash` was refused with \"the base branch policy prohibits the\nmerge\". GitHub evaluates required_signatures against every commit in the PR and\nrefuses before it creates the squash commit.\n\nUnsigned commits must be re-signed, which means a rebase. Says so now, and points\ncontributors at a maintainer rebase rather than leaving them to untangle it.\n\n* docs(pr-template): guard the changelog against concurrent-merge clobber\n\nThe template asked for a CHANGELOG entry only when the public API changed, and\nsaid nothing about the case that actually bites: two PRs editing the same\nchangelog block, the later merge silently winning with no test to catch it.\nThat happened on gaspatchio/xl-marinade#8, whose speedup vanished from its\nrelease notes.\n\nMakes the entry conditional on user-visible change rather than API surface, and\nadds an explicit re-check when main has moved under an open PR.",
          "timestamp": "2026-08-08T11:06:54+12:00",
          "tree_id": "a73d21674a045774bfbdf59221773d69e6e38b77",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/239c92c7f5beec9d340de6aefee4d46a0028ebe3"
        },
        "date": 1786144573302,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.848,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.888,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.669,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 12,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.767,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 8.62,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.451,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2217.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 19.922,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 50.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 44.17,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.525,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3960.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.058,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 622.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.36,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.697,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4219.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 116.322,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 859.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 4.91,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "3908b8247152d2362401e950bb00b043a237d994",
          "message": "fix(deps): bump cryptography to 50.0.0; filter the unreachable pymdown ReDoS advisory (#88)\n\nTwo new High advisories landed in OSV and now fail the scheduled scan on\nevery main push. cryptography 49.0.0 (PYSEC-2026-3552 / GHSA-g6cj-pr64-35w5,\nCVSS 8.2) has a published fix — take it via the lockfile; it is transitive\ndev tooling (authlib, google-auth, joserfc, pyjwt, secretstorage), nothing\nin the wheel's runtime closure.\n\npymdown-extensions (GHSA-gm37-52c6-37mw, ReDoS in the default inline\nprocessors, CVSS 7.5) is fixed only in 11.0.1, which the resolver cannot\nreach: marimo 0.23.13 pins pymdown-extensions>=10.21.2,<11 — the same\nversion-lock already documented for GHSA-9xwg-3r6f-jcx2. Filter it with\nthe same reachability reasoning and the same revisit trigger.",
          "timestamp": "2026-08-08T11:46:22+12:00",
          "tree_id": "409b6f9627f19e98c63a80cefff7983fe972b7d6",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/3908b8247152d2362401e950bb00b043a237d994"
        },
        "date": 1786146934507,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.954,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.99,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.655,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 12.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.871,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 8.96,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.458,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2183.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.306,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 44.34,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.556,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3912.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.559,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 603.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.48,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 24.055,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4157.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 116.703,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 856.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 4.85,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "5310176fbf7e13c402841d53f487a3c39799d9ee",
          "message": "fix(assumptions): lookup() cooperates with proxies in either operand order (#84)\n\n* fix(assumptions): lookup() cooperates with proxies in either operand order\n\npl.Expr's binary operators raise on a ColumnProxy/ExpressionProxy operand\ninstead of returning NotImplemented, so Python never offers the proxy its\nreflected method — lookup(...) * af.v raised while af.v * lookup(...)\nworked. Which of two mathematically identical spellings crashes is exactly\nthe kind of trap the formula-is-the-code promise forbids.\n\nlookup() now returns ProxyAwareExpr, a pl.Expr subclass whose operators\nunwrap a proxy operand to its underlying expression and re-wrap their\nresults, so the property survives operator chains\n(lookup * af.a * af.b). isinstance(x, pl.Expr) stays true — no new type\nfor callers to know about, and every existing annotation still holds.\n\nCloses #67.\n\n* fix(column): delegate proxy-operand operators to the proxy layer; extend the contract to rollforward and Schedule exprs\n\nReview hardening of the gh#67 fix. The red-team probe matrix caught a\nreal divergence in the first design: unwrapping the proxy operand and\ndelegating to raw polars bypassed the proxy layer's operator shims, so\nlookup(...) ** af.list_col raised (polars has no list pow) while the\nreverse order worked — the same asymmetry class gh#67 describes, one\nshape up.\n\nProxyAwareExpr now hands a proxy operand the whole operation via the\nreflected operator: the proxy layer stays the single owner of operator\nsemantics, current and future shims included, and the result is the\nframe-native ExpressionProxy with the full accessor surface. Non-proxy\noperands delegate to polars unchanged and re-wrap.\n\nThe same either-order contract now covers the other bare-Expr surfaces a\nmodel combines with af columns — CompiledRollforward.expr_for /\nincrement_for, the collector's self-contained exprs, and the\nSchedule.*_expr family.\n\nA 40-cell operator x shape x operand-order matrix checks every cell\nagainst a pure-Python reference so the two dispatch routes can never\ndiverge silently. One cell is xfail: scalar base ** list-valued\nexpression exponent, a pre-existing proxy-layer gap (gh#89). The\noperator-only boundary of the guarantee is documented in the module and\nlookup docstrings; the raise-not-NotImplemented root cause is filed\nupstream as pola-rs/polars#28748.",
          "timestamp": "2026-08-08T12:29:02+12:00",
          "tree_id": "a4538836236d2a4fc25d12a0c4be3489e06ab523",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/5310176fbf7e13c402841d53f487a3c39799d9ee"
        },
        "date": 1786149514249,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.915,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.985,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.675,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 11.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.682,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 8.42,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.466,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2145.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 19.795,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 50.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 42.48,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.574,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3885,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.028,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 623.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.23,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 24.02,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4163.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 117.535,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 850.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 4.89,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "51a86c110bfb73b98191269ee2e564aee6bb754b",
          "message": "release: v0.8.0 — rounding is requested by name, and lookups commute (#90)\n\nThe v0.6.0 field-test issue batch (#66–#68, #70–#73) plus the preceding\nrollforward hardening. New: .excel.round with Excel's half-away-from-zero\non per-period columns (the never-implemented panicking wrappers are\nremoved), a rollforward Round op on the same rule by design, and a\ncorridor test on deduct_nar with a negative NAR refusing to run. Fixed:\nlookup() and the other bare-Expr surfaces cooperate with proxies in\neither operand order, only declared columns become dimension keys, scalar\nrollforward inputs broadcast across periods, and the length-mismatch\nerror points at what fails. Plus the cryptography 50.0.0 bump and the\nreviewed pymdown advisory filter.\n\nVersion stamps in core/Cargo.toml, bindings/python/Cargo.toml,\nbindings/python/pyproject.toml; Cargo.lock and uv.lock regenerated\n(uv lock --check passes).",
          "timestamp": "2026-08-08T13:38:48+12:00",
          "tree_id": "2063e3a8d0ce1f82739353fa8ebc58601be1dad2",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/51a86c110bfb73b98191269ee2e564aee6bb754b"
        },
        "date": 1786153684770,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.913,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.332,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.228,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 35.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.875,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 25.77,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.458,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2183.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.259,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 44.23,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.543,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3932.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.666,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 600,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.55,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.752,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4210.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 121.083,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 825.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.1,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "1d2c38f74ba46b50cdffd727288c65f1cd0bc0a8",
          "message": "fix(rollforward): name the real capture-slot rule when a declared point is unreadable (#97)\n\nCapture slots exist for each state's eop and for points an Op targets;\ndeclaring a point in points=(...) alone does not capture it. The old\nKeyError said 'declare the point' — a no-op when the point is already\ndeclared, which sends the user in a circle. The error now states which\nprecondition failed (unknown state, undeclared point, or declared but\nuntargeted), lists what IS captured for the state, and names the next\nmove — target the point with an Op, or read an opening balance as the\nprior period's eop via .projection.previous_period().\n\nBoth extraction surfaces (CompiledRollforward.expr_for and the shared\ncollector) now raise through one helper, so the messages cannot drift.\n\nFixes #93.",
          "timestamp": "2026-08-08T20:33:05+12:00",
          "tree_id": "5da8aaeea02f8881ccb12004477f864c47c785cf",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/1d2c38f74ba46b50cdffd727288c65f1cd0bc0a8"
        },
        "date": 1786178482991,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 2.41,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 5.245,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.152,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 52.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 4.596,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 30.24,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.319,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3134.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 17.021,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 58.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 53.36,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.622,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 6165.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 14.092,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 709.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 8.69,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 15.114,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6616.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 106.437,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 939.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 7.04,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "5007e1c420fa6733b79df1fa9f0a8f1ea4137e73",
          "message": "docs(agents): skill routing table names the real skill names (#99)\n\nThe routing table listed quickstart, model-building, etc. — names that\nexist nowhere: the canonical names are gaspatchio-quickstart and\nfriends, and Claude Code invokes them plugin-prefixed as\ngaspatchio:gaspatchio-model-building. An agent following the table as\nwritten asks for skills that don't resolve. Also adds the missing\ngaspatchio-extending row and fixes the reversed extending-gaspatchio\nreference in the Extending section. Flagged in round one of the UL\nconversion (P2 loose end); made urgent by the clean-room rerun, where\nskill routing is the variable under test. copilot-instructions\nregenerated.",
          "timestamp": "2026-08-08T20:50:59+12:00",
          "tree_id": "e2d61fbc1c7559db7519e1f3c3312a2c4d15d2e6",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/5007e1c420fa6733b79df1fa9f0a8f1ea4137e73"
        },
        "date": 1786179557138,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 3.326,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 3.217,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.146,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 54.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 4.637,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 31.76,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.351,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2849,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 16.842,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 59.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 47.98,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.913,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5227.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 13.909,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 719,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 7.27,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 17.742,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 5636.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 96.799,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 1033.1,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.46,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "01d554dcf6cf1fae68c59f80267392a737d8a1ea",
          "message": "release: v0.8.1 — the surface tells the truth (#100)\n\nVersion stamps 0.8.0 → 0.8.1 in core/Cargo.toml,\nbindings/python/Cargo.toml, and bindings/python/pyproject.toml, with\nCargo.lock and uv.lock regenerated to match, plus the CHANGELOG entry.\n\nPatch-only: #96 (gspio tutorial reaches the shipped rollforward\npatterns, gh#94), #97 (capture-slot errors name the real rule, gh#93),\n#98 (track_increments=True refuses loudly at build time, refs gh#69).\nNo numeric behaviour changes.",
          "timestamp": "2026-08-08T21:07:26+12:00",
          "tree_id": "867a41d4565773529b115ca7765815ed3656b70f",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/01d554dcf6cf1fae68c59f80267392a737d8a1ea"
        },
        "date": 1786180630675,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 2.036,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.54,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.225,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 35.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 6.128,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 27.24,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.456,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2193,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.721,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 48.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 45.44,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.476,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4038.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 17.318,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 577.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.99,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 22.774,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4391,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 123.828,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 807.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.44,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "4692029197f4eb802ca161b509f78b0d34a01bfb",
          "message": "fix(accessors): gate list path on shape, not proxy type, so composed expressions convert element-wise (#105)\n\nto_monthly(), compound(), and cumulative_survival() gated their list\npath on isinstance(proxy, ColumnProxy), so a composed list-valued\nExpressionProxy fell through to the scalar path and refused to run at\ncollect (pow on list[f64], cum_prod on list). Gate on the resolved\nshape alone — the pattern PR #85 established for excel.round; both\nproxy types resolve .shape identically.\n\nServes 'Meet you where you are': a composed per-period expression is\nthe same shape the user already had, and the accessor now accepts it.\n\nFixes #86",
          "timestamp": "2026-08-09T11:18:37+12:00",
          "tree_id": "302976df27e98e9aba604bc033c6af1e96555af8",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/4692029197f4eb802ca161b509f78b0d34a01bfb"
        },
        "date": 1786231678602,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.901,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.416,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.141,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 56.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.744,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 40.74,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.455,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2197.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 19.988,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 50,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 43.93,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.496,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4006.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.22,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 616.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.5,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.285,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4294.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 118.467,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 844.1,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.09,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "0000b0b3908078ec95e5058a98bd63a2e363ad2f",
          "message": "fix(column): resolve bare-expression shapes in the pow dispatch, so scalar ** lookup(list key) works (#106)\n\nThe pow shim's operand detection only recognised proxy operands, so a\nbare pl.Expr exponent (e.g. Table.lookup over a list key) was treated\nas scalar and handed to raw polars pow, which has no list support.\nResolve a bare expression's shape from the schema the same way\nExpressionProxy does (_shape_from_expr_dtype), extracted into a\n_pow_arg_is_list helper.\n\nFlips the operator x shape matrix xfail cell\n(list_x_scalar/pow/proxy_first) to a passing assertion, as gh#89\nspecified.\n\nFixes #89",
          "timestamp": "2026-08-09T19:49:59+12:00",
          "tree_id": "c760f7133b415088c889a366834ffc6b0da25704",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/0000b0b3908078ec95e5058a98bd63a2e363ad2f"
        },
        "date": 1786262363040,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.893,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.27,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.152,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 52.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.742,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 37.78,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.452,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2212.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.152,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 44.58,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.513,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3979.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.482,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 606.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.56,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.573,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4242.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 117.784,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 849,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "0c0884e2385c1f4924f10f9d668997c56239d7d6",
          "message": "docs(skills): formula_pattern cannot signal a mixed binding — teach the distribution query (#107)\n\n* docs(skills): formula_pattern is one row's formula — teach the distribution query, not trust in the column\n\nThe conversion reference claimed formula_pattern 'reports the dominant\npattern, not the exception'; on merged mixed bindings it reports one\nrow's formula — in the observed cases the first row's, which is\nprecisely the exception (upstream: gaspatchio/xl-marinade#12, the\nschema stores a single formula id per binding). Replace the claim with\nthe defensive truth and the Counter-over-formula_r1c1 idiom the\nround-three clean-room run used to catch it.\n\nRefs #103\n\n* docs(skills): make the distribution query runnable from the binding row\n\nThe worked example bound sheet/col/first_row/last_row without saying where\nthey come from, and agent_cells_light stores col as a 1-based number — a\nreader deriving the letter from the binding address gets zero rows with no\nerror. Parse the binding's own A1 range instead; snippet executed against a\nreal IR (capital-regimes erm-153 extract) before committing.\n\nAddresses Greptile review on #107.",
          "timestamp": "2026-08-09T20:20:55+12:00",
          "tree_id": "a5beb9e7f0c8f36d9952b5b146aa1a589e51d62b",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/0c0884e2385c1f4924f10f9d668997c56239d7d6"
        },
        "date": 1786264210822,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.885,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.823,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.147,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 54.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.958,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 40.53,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.461,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2169.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 19.879,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 50.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 43.12,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.44,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4098.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.457,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 607.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.74,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 22.828,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4380.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 123.791,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 807.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.42,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "0c0884e2385c1f4924f10f9d668997c56239d7d6",
          "message": "docs(skills): formula_pattern cannot signal a mixed binding — teach the distribution query (#107)\n\n* docs(skills): formula_pattern is one row's formula — teach the distribution query, not trust in the column\n\nThe conversion reference claimed formula_pattern 'reports the dominant\npattern, not the exception'; on merged mixed bindings it reports one\nrow's formula — in the observed cases the first row's, which is\nprecisely the exception (upstream: gaspatchio/xl-marinade#12, the\nschema stores a single formula id per binding). Replace the claim with\nthe defensive truth and the Counter-over-formula_r1c1 idiom the\nround-three clean-room run used to catch it.\n\nRefs #103\n\n* docs(skills): make the distribution query runnable from the binding row\n\nThe worked example bound sheet/col/first_row/last_row without saying where\nthey come from, and agent_cells_light stores col as a 1-based number — a\nreader deriving the letter from the binding address gets zero rows with no\nerror. Parse the binding's own A1 range instead; snippet executed against a\nreal IR (capital-regimes erm-153 extract) before committing.\n\nAddresses Greptile review on #107.",
          "timestamp": "2026-08-09T08:20:55Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/0c0884e2385c1f4924f10f9d668997c56239d7d6"
        },
        "date": 1786336178140,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 3.664,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.276,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.112,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 71.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.357,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 47.83,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.32,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3125,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 17.049,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 58.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 53.28,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.646,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 6075.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 14.245,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 702,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 8.65,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 15.437,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6477.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 110.346,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 906.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 7.15,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "9e30a3b55103582f3c3696082dafc7f495512051",
          "message": "docs(skills): draw the proxy duck-typing boundary — clip and when/then, not *_horizontal (#108)\n\n* docs(skills): draw the proxy duck-typing boundary — polars free functions don't know af['col']\n\nThe model-building skill claimed the bracket form 'works everywhere';\npl.max_horizontal(af['a'], af['b']) raises 'cannot create expression\nliteral for value of type ColumnProxy' (gh#102). Scope the claim to\ngaspatchio call sites and teach the working idioms: .clip() for the\nExcel MAX/MIN clamp, when/then/otherwise for element-wise max of two\ncolumns (broadcasts on list columns, which the horizontal functions\nwould not). Both idioms executed on 0.8.1 before documenting.\n\nRefs #102\n\n* docs(skills): state the null contract on the when/then max idiom\n\nThe conditional max is not Excel's blank-ignoring MAX: a null comparison\ntakes the otherwise branch (MAX(7, null) -> null where Excel returns 7),\nand on list columns the mask blend nulls any element where either operand\nis null — executed on both shapes before writing this down. The doc's job\nis naming silent divergences from the spreadsheet being translated; this\nwas one.\n\nAddresses Greptile review on #108.",
          "timestamp": "2026-08-14T15:24:37+12:00",
          "tree_id": "3b8d50e25cb79d7704311154d341eb18799b2a5a",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/9e30a3b55103582f3c3696082dafc7f495512051"
        },
        "date": 1786678433667,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.856,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.902,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.14,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 57.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.831,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 41.65,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.456,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2193,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 19.66,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 50.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 43.11,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.531,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3951,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.022,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 624.1,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.33,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.733,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4213.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 115.904,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 862.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 4.88,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "b511ab8f9bf7ae3dd612f55955f32be0ba06dd30",
          "message": "feat(rollforward): round_charge — round the individual flow, not the state (#112)\n\n* feat(rollforward): round_charge rounds the individual flow, not the state\n\nSpreadsheets round individual charges inside the recursion and leave\nthe running balance unrounded — s -= ROUND(coi, 2) — a placement the\nvocabulary could not express: Round targets the state and discards the\nsub-cent residue every period. The two agree only while the balance is\nan exact multiple of the rounding unit, so the mechanism difference\nsurvives testing and drifts at scale.\n\nround_charge: int | None on charge/grow/deduct_nar rounds the computed\nflow (half away from zero, Excel's rule, shared round_half_away helper\nwith the Round op) before applying it, leaving the state to carry its\nresidue forward. Under end-of-period NAR timing the exact charge is\nsolved first, then rounded — rounding does not participate in the\nclosed-form solve, and this is documented at the call site.\n\nSerde-defaulted on the kernel op enum, so previously-serialised IRs\nkeep the unrounded behaviour.\n\nFixes #92\n\n* fix(rollforward): refuse non-int round_charge at construction\n\n2.0 and True both survived the range check (bool is an int subclass) and\ntravelled to the kernel's Option<i32>, failing at compile/collect with a\nserde error that never names round_charge. Refuse at verify() instead,\nnaming the argument and the fix — the same construction-time honesty as\nthe bounds check beside it (Sharp knives: refuse to run rather than fail\nopaquely later). Red test first. Also settles two pre-existing D205s in\nthis PR's own Grow/GrowCapped docstrings so the branch lints clean.\n\nAddresses Greptile review on #112.",
          "timestamp": "2026-08-16T16:20:42+12:00",
          "tree_id": "5bcbf4546ee5d0658ef448bb13cb7b26b44c4d92",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/b511ab8f9bf7ae3dd612f55955f32be0ba06dd30"
        },
        "date": 1786854557048,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 4.885,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 3.885,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.113,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 70.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 4.977,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 44.04,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.316,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3164.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 17.287,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 57.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 54.71,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.644,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 6082.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 14.343,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 697.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 8.72,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 15.33,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6523.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 110.776,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 902.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 7.23,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "744242a6028b8b3868509b618d8cd89640e71bf8",
          "message": "fix(typing): heal the two mypy errors merge skew left on main (#125)\n\nEach tranche PR was mypy-clean against the main it branched from; the\ncombination is not. #109's truthful stubs made the assignment ignore in\n_passes.py redundant, and _builder's duck-typed pass-through now returns\nan unlaundered Any. CI only gates stubtest, so this never went red\npublicly — but the documented dev standard is both checkers pass, and\nthe next branch to run mypy locally inherits the noise.\n\nVerified: uv run mypy gaspatchio_core/rollforward/ clean; rollforward\nsuite 229 passed on the current kernel build.",
          "timestamp": "2026-08-16T19:58:16+12:00",
          "tree_id": "a1defa862230103b5cf1c4333c12929a2284fc6c",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/744242a6028b8b3868509b618d8cd89640e71bf8"
        },
        "date": 1786867664010,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.914,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.374,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.141,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 56.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.845,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 41.45,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.451,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2217.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 19.838,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 50.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 43.99,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.497,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4004.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.355,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 611.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.55,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.547,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4246.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 117.509,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 851,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 4.99,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "d7616b20f72dc0d41c87ad4c6bdc0f97c77a525c",
          "message": "release: v0.8.2 — the recursion tells the whole truth\n\nReal per-op increment emission closes the #69 arc; round_charge places ROUND on the flow as source spreadsheets do (#92); between() scope sticks to its handle (#101); truthful stubs un-blind the rollforward API (#104); shape-gated conversions (#86, #89); skill honesty (#102, #103).",
          "timestamp": "2026-08-16T20:26:56+12:00",
          "tree_id": "28e43bada9956aeb8e736ae581ea08a8047dd50c",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/d7616b20f72dc0d41c87ad4c6bdc0f97c77a525c"
        },
        "date": 1786869387010,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.9,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.45,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.147,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 54.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.832,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 39.67,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.458,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2183.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.846,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 48,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 45.52,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.536,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3943.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.787,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 595.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.62,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.455,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4263.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 120.825,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 827.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.15,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "d7616b20f72dc0d41c87ad4c6bdc0f97c77a525c",
          "message": "release: v0.8.2 — the recursion tells the whole truth\n\nReal per-op increment emission closes the #69 arc; round_charge places ROUND on the flow as source spreadsheets do (#92); between() scope sticks to its handle (#101); truthful stubs un-blind the rollforward API (#104); shape-gated conversions (#86, #89); skill honesty (#102, #103).",
          "timestamp": "2026-08-16T08:26:56Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/d7616b20f72dc0d41c87ad4c6bdc0f97c77a525c"
        },
        "date": 1786938522900,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.916,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.457,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.149,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 53.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.784,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 38.82,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.457,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2188.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.213,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 44.23,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.516,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3974.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.456,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 607.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.54,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.427,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4268.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 117.602,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 850.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.02,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "9892cbd070981b826b5b2e133b4db7efffdcc935",
          "message": "feat(frame): pass maintain_order through ActuarialFrame.join (#131)",
          "timestamp": "2026-08-17T19:33:07+12:00",
          "tree_id": "071678f69e9ac220b1648f20fa0a646ea28f2161",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/9892cbd070981b826b5b2e133b4db7efffdcc935"
        },
        "date": 1786952541081,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.86,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.353,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.144,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 55.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.72,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 39.72,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.447,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2237.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.054,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 44.86,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.481,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4030.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.21,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 616.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.53,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.167,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4316.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 118.413,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 844.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.11,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "0bfbf8c431c9c12a1eea6885a5a4bd34b518ef92",
          "message": "refactor(column): reflected mask operators delegate to masks.py (#132)",
          "timestamp": "2026-08-17T19:43:45+12:00",
          "tree_id": "c507852842ebb999d43c1224cfc945277400eaad",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/0bfbf8c431c9c12a1eea6885a5a4bd34b518ef92"
        },
        "date": 1786953194402,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.889,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.338,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.145,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 55.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.642,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 38.91,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.45,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2222.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 19.775,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 50.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 43.94,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.494,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4009.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 15.935,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 627.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.39,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.201,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4310.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 117.522,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 850.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.07,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "6dac1471b88ecab7e0b6dfc1eb5dcbf4aa4981cb",
          "message": "feat(graph): calc-graph nodes carry shape and kind from the shape SOT (#134)\n\n* feat(graph): calc-graph nodes carry shape and kind from the shape SOT\n\nThe lineage graph classified columns only by raw dtype string, while\nthe framework's own shape/kind vocabulary (scalar/list,\nvalue/boolean_mask) lived unwired next door in column/shape.py. Expose\ntwo dtype-only helpers on the SOT (shape_from_dtype, kind_from_dtype —\nsame rules, one home; _shape_from_schema now routes through the former)\nand stamp every graph node with both at construction. Lineage output\nnow speaks the same shape language as the dispatch layer.\n\n* feat(graph): backfill node dtype/shape/kind from the collected schema\n\nTracing-time dtype inference is a per-assignment probe and can return\nNone, and a probe failure cascades to downstream assignments — those\nnodes exported shape/kind as unknown even though the frame's collected\nschema knows the answer. After building the graph, resolve any\nstill-unknown dtype/shape/kind from the schema; a schema failure\ndegrades to the traced values rather than breaking export.",
          "timestamp": "2026-08-17T19:58:25+12:00",
          "tree_id": "9f9b3abfcb5cc6cfced9029d32283eb8f6d3d78f",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/6dac1471b88ecab7e0b6dfc1eb5dcbf4aa4981cb"
        },
        "date": 1786953965261,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 4.026,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 3.606,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.1,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 80,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 6.665,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 66.65,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.283,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3533.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 14.739,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 67.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 52.08,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.405,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 7117.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 12.276,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 814.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 8.74,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 13.093,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 7637.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 92.333,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 1083,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 7.05,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "db9b0299c7b86bbe2fbb6cb16ea68656f242a5d8",
          "message": "perf(bench): generate model points instead of committing 22.8 MB of LFS (#140)\n\n`benches/fixtures/age-last-smoking-{1k,100k}.parquet` fed only the assumption-table\nlookup benchmarks, and almost all of it was redundant: every list column is a pure\nfunction of five scalars per policy, so 100,000 policies expand to 64.4M projection\nmonths from ~500 KB of real entropy.\n\nLFS bandwidth is billed to the repository owner on every fetch, including\nthird-party clones of this public repo — 2,316 clones from 356 unique cloners in\n14 days, largely the plugin marketplace, none of which need benchmark fixtures.\n#139 scoped and cached CI's fetches; removing the object from the checked-out tree\nmeans it is never fetched by anyone. `core/benches/**` drops from 22.86 MB to ~50 KB.\n\n`benches/common/mod.rs` generates the frame from a per-policy SplitMix64 stream\nseeded off the policy index, so a policy's attributes depend only on its index and\n`model_points(1_000)` is exactly the first 1,000 rows of `model_points(100_000)` —\nthe nesting the cross-size benchmarks rely on. Wrapping integer arithmetic only, so\nLinux and Windows agree. Both sets are memoised; previously the bench groups did\nfive full 22 MB parquet reads per run.\n\nAlso removes the unreferenced 100-row `age-last-smoking.parquet` seed. The copy at\nbindings/python/jobs/example/ is a different consumer and is untouched.\n\nFidelity vs the retired fixtures, measured before deletion: identical schema,\nidentical row count, 950 vs 950 distinct (issue_age, duration) combinations, and\n64,303,576 vs 64,352,584 exploded projection months (-0.08%).\n\ncore/tests/bench_model_points.rs pins schema, every derivation, scalar/list\nagreement, the prefix property, determinism and key-space coverage.\n\nExpect a one-time ~9% step down on array_lookup_1k and array_vector_lookup_1k.\nThe compute-bound hash_vector case is flat at +0.3%, so the lookup workload is\nequivalent; the array delta was not isolated (data volume, key diversity and\nchunking all ruled out). Far inside the 200% alert threshold.",
          "timestamp": "2026-08-18T14:19:27+12:00",
          "tree_id": "7d1ea29e9f087b2877bfae7377ead557b88aae98",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/db9b0299c7b86bbe2fbb6cb16ea68656f242a5d8"
        },
        "date": 1787020170854,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 2.065,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.542,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.154,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 51.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 6.193,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 40.21,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.474,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2109.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 22.04,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 45.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 46.5,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.549,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3923.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 17.14,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 583.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.72,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.598,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4237.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 120.651,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 828.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.11,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "e13687a5d92127353633e50da6bca3880154d40c",
          "message": "docs(tutorials): state the run-model contract where __main__ teaches the standalone form (#136)",
          "timestamp": "2026-08-18T18:22:16+12:00",
          "tree_id": "4f16303432f3f9af1467c09d8b73cdc667ec1fed",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/e13687a5d92127353633e50da6bca3880154d40c"
        },
        "date": 1787034726359,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 2.83,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 4.635,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.131,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 61.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.59,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 42.67,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.378,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2645.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.154,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 53.32,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.967,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5083.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 17.254,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 579.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 8.77,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 18.198,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 5495.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 133.678,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 748.1,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 7.35,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "b3111b5cbced6be05d2a5e77331b52e2e4dfff51",
          "message": "fix(assumptions): refuse lookups from a superseded Table object (#137)\n\n* fix(assumptions): refuse lookups from a superseded Table object\n\nTables resolve by name at execution time (last-writer-wins), so a\nscenario override built before load_assumptions() silently resolved to\nbase data and the sweep reported zero sensitivity — the run succeeded,\nthe numbers were plausible, and the shock never happened (#116, vm20\nclean room L8).\n\nRefuse at the point of guaranteed wrongness: lookup() on a Table whose\nname has since been re-registered with different content now raises\nTableSupersededError naming the hazard and the fix. Registration itself\nstays permissive — same-name tables across different models in one\nprocess and identical-content re-runs (#39 reentrancy) are legitimate\nand untouched, which is also why the issue's registration-time\nrefusal was rejected: table names like \"mortality\" are reused\npervasively across independent models.\n\nFixes #116\n\n* fix(assumptions): extend() re-stamps the content identity it registers\n\nReview catch (Greptile P1 on the PR): extend() appended to the Rust\nregistry and to self._df but left both compared content hashes at the\npre-extension value. A later registration of the ORIGINAL data then\nread as idempotent reentrancy, and a lookup from the extended object\npassed the superseded guard while resolving to data that had silently\nlost the appended rows — the exact class of silent wrong the guard\nexists to refuse.\n\nextend() now re-sorts the concatenated frame by its key columns\n(restoring the _process_data invariant) and re-stamps both the object's\nand the registry's content hash from it.\n\nRefs #116\n\n* fix(assumptions): record the registered hash only after registration succeeds\n\nReview catch (Greptile, second pass): _process_data wrote the new\ncontent hash into the supersession dict before calling the Rust\nregistry. A failed replacement left the dict holding a hash the\nregistry never accepted, and the guard then wrongly refused lookups\nfrom the still-valid previous table. The write ordering predates this\nPR, but it only became load-bearing when the guard started reading it.\n\nMove the write after the successful register_or_replace_table call;\nthe different-content warning still reads the previous hash first.\n\nRefs #116\n\n* fix(assumptions): make extend() commit registry and identity together\n\nReview catch (Greptile, third pass — same species as the first two):\nthe native append ran before the Python-side concat, so a concat\nfailure after an accepted append left the registry extended while the\nobject and the supersession dict still carried the pre-extension\nidentity — the audit surface attesting data the lookups no longer\nserve.\n\nBuild the post-extension frame and its hash before the native append;\nafter the append succeeds, commit self._df and both hashes with plain\nassignments that cannot fail. Either both sides move or neither does.\n\nRefs #116",
          "timestamp": "2026-08-18T20:05:33+12:00",
          "tree_id": "d58d21eeff1561ef70d36b3f622f83447be3493c",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/b3111b5cbced6be05d2a5e77331b52e2e4dfff51"
        },
        "date": 1787040891207,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.761,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.783,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.147,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 54.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.947,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 40.46,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.457,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2188.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.45,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 48.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 44.75,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.53,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3952.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.491,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 606.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.52,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.611,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4235.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 118.953,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 840.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.04,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "7cbd2c540c8ac8cc09c4aa1c6147d27f3c16d800",
          "message": "feat(cli): docs/knowledge results get dedup and snippet windows by default (#138)\n\n* feat(cli): docs/knowledge results get dedup and snippet windows by default\n\nThe retrieval surface is a CLI chosen for token efficiency, and per-hit\npayload is part of that contract. Two costs broke it: near-identical\nchunks ingested under different doc_ids repeated the same preamble at\nthe top of the ranking (#120), and results inlined whole source\ndocuments — one default query returned ~16 KB, in a workflow whose\nskills mandate a docs lookup before every unfamiliar method (#130).\n\nBoth fixed client-side, after the API returns and before the JSON\nprints, with nothing hidden: near-duplicate hits collapse into the\nfirst-ranked copy and the response reports how many were dropped;\ntexts over the --max-chars budget (default 1500) keep a window around\nthe first query match and carry a marker naming --full. --full or\n--max-chars 0 restores the complete payload. Server-side index dedup\nremains open in the mix repo.\n\nFixes #120\nFixes #130\n\n* fix(cli): dedupe on full texts, anchor snippets at word boundaries\n\nReview catches (Greptile, both confirmed against the observed data):\n\n- The dedupe comparison was capped to the first 2,000 normalised chars,\n  but the observed boilerplate preambles run ~3.5 KB — two chunks\n  sharing the preamble with DIFFERENT substance after it compared\n  identical and the second was silently dropped. Compare the full\n  normalised texts; the quick-ratio gates keep the cost bounded.\n\n- The snippet anchor used str.find, so a query term inside a longer\n  word (\"rate\" in \"generated\") stole the window from the real\n  occurrence later in the document. Word-boundary matches now win;\n  a bare substring hit is kept as fallback (\"flow\" in \"cashflow\")\n  since it still beats windowing the head blindly.\n\nRefs #120 #130\n\n* fix(cli): snippet anchor prefers exact words over inflected prefixes\n\nReview catch (Greptile, second pass): the boundary regex had no\ntrailing check, so an earlier \"rates\" outranked a later standalone\n\"rate\" and the window omitted the passage the query actually names.\n\nThe bare exact-word suggestion would regress the other direction —\nwith only \"rates\" present, the anchor would fall to the substring tier\nwhere mid-word noise (\"generated\") wins again. Three tiers instead:\nexact word, then boundary prefix (inflected forms), then substring;\nthe strongest non-empty tier takes the earliest position.\n\nRefs #120 #130\n\n* fix(cli): judge dedupe on what remains after the shared prefix\n\nReview catch (Greptile, third pass on this surface): a global\nsimilarity ratio cannot separate \"mostly shared boilerplate\" from\n\"duplicate content\" — with a dominant shared preamble, distinct tails\nup to ~1/9 of its length keep the ratio above any fixed threshold, and\nthe observed #120 data shows a single load-bearing sentence is exactly\nwhat follows 3.5 KB of boilerplate.\n\nThe global ratio remains the fast gate; above it, the shared prefix is\nstripped and the remainders judged on their own — at or under 120\nnormalised chars they are trailing noise (a revision stamp) and the\nhits collapse, longer remainders are duplicate only if they are\nthemselves similar.\n\nRefs #120 #130\n\n* fix(cli): dedupe collapses only strict extensions without comparing tails\n\nReview catch (Greptile, fourth pass on this surface): the 120-char\nfloor collapsed both-sided short distinct tails without comparing\nthem, losing a short divergent passage after shared boilerplate.\n\nThe distinction is shape, not length: ingestion noise is a strict\nextension — one text exactly the other plus a trailing stamp — and\nonly that shape may collapse uncompared, with the addendum bounded at\nstamp size (40 chars). Divergent continuations, both texts carrying\ntheir own words past the shared prefix, are compared by ratio however\nshort. Where the heuristic cannot tell, it keeps both: a visible\nnear-duplicate is cheap, silently dropped content is not.\n\nRefs #120 #130",
          "timestamp": "2026-08-18T22:18:10+12:00",
          "tree_id": "2f6a8e11d7b6e9edd0b6e21321cc1acaa913378b",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/7cbd2c540c8ac8cc09c4aa1c6147d27f3c16d800"
        },
        "date": 1787048843167,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.947,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.362,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.137,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 58.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.886,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 42.96,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.454,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2202.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.647,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 48.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 45.48,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.431,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4113.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 17.154,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 583,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 7.06,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 22.683,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4408.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 124.849,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 801,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.5,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "3d447ea7a4523777dd454fd75f5af9cdc06ed6ab",
          "message": "feat(skills): gaspatchio-workbook-conversion — the conversion discipline as a skill (#114)\n\n* feat(skills): gaspatchio-workbook-conversion — the conversion discipline as a skill\n\nThe dedicated conversion skill promised at #41's close, specced by #95\nfrom three independent conversions of the same workbook. It owns the\ndiscipline the other skills don't: the reader trust boundary (fastexcel\ntruncates floats to ~9 sig figs under a String dtype — proven against\nraw sheet XML before any value becomes gold standard), the three-proof\nstructure that makes any residual localise to one question, defined-name\nassumption extraction, faithful-quirk rules, and full-grid\nreconciliation over headline columns.\n\nRegistered in skills.toml between discovery and building; routing table,\ninstall count/list, and generated manifests updated.\n\nFixes #95\n\n* test(skills): execute the workbook-conversion skill's factual claims\n\nThe skill is a document of claims: fastexcel mangles float precision\nbehind a String-dtype inference, round_charge=/.clip()/.round() exist on\nthe API it names, the sibling skills and reference files sit where it\nsays. None of that was guarded — the skill could silently outlive\nreality. Six tests now execute the claims: the truncation repro from the\nHARD GATE table runs live (deliberately failing the day a fastexcel\nrelease fixes the truncation, which is the wanted signal to update the\nskill), cross-references are checked on disk, and the named API surface\nis pinned by signature. Probes are the two from the skill's own table\nthat survive xlsxwriter's %.16g write, so any measured loss belongs to\nthe reader alone; each test was proven red-capable by mutation.\n\nDesign note: ref/30-llm-helpers/specs/2026-08-18-workbook-conversion-\nskill-hardening-design.md.\n\nServes Audit-by-default: the skill's claims now carry executable proof.\nRefs #95.\n\n* docs(skills): xl-marinade 0.3.0 floor and the live caveat set\n\nThe discovery reference's install guidance predated 0.3.0: no version\nfloor, and a caveat paragraph describing #12's first-row formula_pattern\n— fixed upstream 2026-08-15 (formula_pattern is now the dominant\nformula, though it still cannot signal a mixed binding, so the\nread-the-distribution recipe stays). The floor matters because pre-0.3.0\nextracts differ in ways the recipes assume away. The two caveats still\nopen upstream (#14 agent_cells semantics, #16 invisible within-column\nrecurrences) are now stated where the recipes are, verified against the\nlive issue tracker 2026-08-18. The conversion skill gets a two-line\nTooling pointer only — the discovery reference owns the detail, per the\nskill's own ownership table.\n\nRefs #95.\n\n* chore(plugin): bump to 1.1.0 so installed plugins receive the new skill\n\n/plugin update no-ops on an unchanged version string even when skill\ncontent changed — observed twice (this plugin and xl-marinade's). At\n1.0.0 an installed user would never receive the eighth skill. Minor\nbump for a new skill; manifests regenerated via gen_skill_manifests.py\n(version-only diffs).\n\nRefs #95.",
          "timestamp": "2026-08-19T08:43:48+12:00",
          "tree_id": "f9c451603dbdbc86e42a50a3bb605a904a4c5ae7",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/3d447ea7a4523777dd454fd75f5af9cdc06ed6ab"
        },
        "date": 1787086381526,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.89,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.392,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.143,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 55.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.669,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 39.64,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.453,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2207.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 19.832,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 50.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 43.78,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.518,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3971.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 15.831,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 631.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.29,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.477,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4259.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 116.984,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 854.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 4.98,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "88f8f1dcf72978e8cc1d963517c1d48b8f185e9a",
          "message": "chore(deps): bump ruff 0.11.12 → 0.16.3, with the lockfile (#144)\n\n* chore(deps): bump ruff 0.11.12 -> 0.16.3, with the lockfile\n\nReplaces the ruff half of dependabot #124, which died in CI at uv sync\n--locked because the bump landed without a lockfile update. The pip\ngroup also bundled polars 1.42.1 -> 1.43.2 into the same PR — polars is\nthe engine under everything and gets its own deliberately-tested pass\n(with cargo #1), so the group PR is being split rather than merged.\n\nVerified under 0.16.3: uv sync --locked clean; skills suite 144 passed;\nthe 5 excel.py doctest failures in the local --doctest-modules\ninvocation are byte-identical on main under the old pin (pre-existing,\ndate-dependent, not the bump). Formatter drift measured, not applied:\n0.16.3 wants to reformat 20 more files and reports ~21 new findings on\nthe existing debt baseline — CI does not gate ruff, and that churn\nbelongs to a deliberate cleanup commit, not a version bump.\n\n* fix(docstrings): pin the snippet gate's rule set — it floated on ruff defaults\n\nThe docstring harness lints every example with 'ruff check --isolated',\nwhich inherits whichever rule set the installed ruff defaults to. Ruff\n0.16 added import-sorting to its defaults, so the version bump turned\n70 examples red in CI — I001 on two-line import blocks — with no code\nhaving changed. Same species as the #137 lesson: state a gate reads\nmust be written on the gate's own schedule, and a dependency's default\nselect is someone else's schedule.\n\nThe invocation now pins --select E4,E7,E9,F — the correctness rules the\ngate has always actually enforced (syntax errors, undefined names,\nunused imports). Import-order style in examples becomes a deliberate\nchoice for a future cleanup, not a side effect of an upgrade. A new\nharness test locks this: an unsorted-but-valid import block must lint\nclean, red-first verified under 0.16.3 before the pin.\n\nVerified after: 15 harness tests green; 74 examples across the\npreviously-failing files (date.py, excel_functions/, projection.py)\ngreen under 0.16.3.",
          "timestamp": "2026-08-19T16:15:25+12:00",
          "tree_id": "10999482167a0fd61b8b7ed7bfa69410e5ecafb7",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/88f8f1dcf72978e8cc1d963517c1d48b8f185e9a"
        },
        "date": 1787113473743,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.856,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.168,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.139,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 57.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.698,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 40.99,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.446,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2242.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 19.623,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 51,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 44,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.404,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4159.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.324,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 612.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.79,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 22.707,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4403.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 122.643,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 815.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.4,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "942513b92feb2ac449482f9852208900d7fe3660",
          "message": "feat(projection): cumulative_survival accepts survival-shaped input (#143)\n\nA reserving workbook hands you a combined persistency px = (1-qx)(1-lapse)\nfar more often than a bare decrement rate — and the only way to feed it\nto cumulative_survival was to invert it so the method could undo the\ninversion. 1-(1-px) is exact only while px >= 0.5 (Sterbenz); a VM-20\nshock-lapse year sits at px = 0.199, where the round trip loses bits\nthat a strict tie-out sees (vm20 room: 2.1e-17 vs the workbook's cached\nvalues where the direct product is 0.0e0). The error is tiny and\navoidable for free — and it lived in the method whose name is exactly\nwhat a reserving model reaches for.\n\ncumulative_survival(from_survival=True) cumulates the factors directly,\nno inversion anywhere, list and scalar paths both; the timing parameters\nmean the same thing in both shapes. The docstring documents the\ninversion hazard next to the timing notes (per the #42 precedent that\nadjacent traps belong in the method's own contract) and carries an\nexecutable example whose output table is identical to the rate-shaped\nexample — same numbers, honest input shape.\n\nServes Meet-you-where-you-are (accept the shape the source hands you)\nand Audit-by-default (bit-exact against the gold standard where the\nround trip is not). Closes #118.\n\nVerified: 65 projection tests + 42 docstring examples green; stubtest\nclean across 266 modules; ruff/mypy/format deltas zero vs baseline\n(1/51/4 findings and 4 mypy errors are main's pre-existing debt).",
          "timestamp": "2026-08-19T16:45:12+12:00",
          "tree_id": "9f272ed53a46bb148e179edcb2b943a231e23289",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/942513b92feb2ac449482f9852208900d7fe3660"
        },
        "date": 1787115264583,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 3.228,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 3.489,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.122,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 65.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.682,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 46.57,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.341,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2932.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 18.807,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 53.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 55.15,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.824,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5482.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 15.825,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 631.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 8.68,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 16.893,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 5919.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 120.099,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 832.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 7.11,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "a61ed0032da0e2aae3248a46f65517986646f436",
          "message": "test(docstrings): make the pinned rule-set guard fully binding (#146)\n\n* test(docstrings): make the rule-set guard fully binding\n\nCode review on the pin surfaced three gaps. The guard test's\nexcept-ImportError skip was dead code — lint() reports a missing ruff\nas an issue string, never an exception — so a ruff-less environment\nwould have failed with the misleading floating-defaults message; the\nskip now keys off the issue text. The pin was also only half-guarded:\nnothing proved E4 or E7 actually fire, so a trimmed select would pass\nthe suite silently — the new families test pins all four (E401, E711,\nE999, F821) and goes red under a mutated select (verified). And the\nfixture was mislabelled unsorted_imports when its imports are correctly\nordered — I001 fires on the missing blank line between sections.\n\n* docs(ref): align the docstring README with the correctness-only gate\n\nThe README still told authors that import ordering, formatting, and\nline length fail CI — contradicting the gate's pinned E4,E7,E9,F rule\nset. A contributor following it would re-add style rules to the select\nand re-red the ~70 examples the pin just rescued. Style guidance stays\nas recommendation; only correctness is stated as gated.\n\n* test(docstrings): pin what E999 actually guards — the rewrite, not the select\n\nGreptile round 2: ruff's parser diagnostics are select-independent\n(verified at 0.16.3 — identical invalid-syntax output with and without\nE9), so the families test's E999 case could never detect E9's removal.\nE9 leaves the firing cases; syntax surfacing gets its own test pinning\nthe harness's rewrite to the stable E999 prefix — which is genuinely\nversion-fragile: 0.11.12 emits code null for the same input and the\nrewrite misses it, observed live when a stray resync downgraded the\nvenv. That pin now reds at the bump that changes the shape again.\n\n* docs(ref): imports that do not resolve are the execution check's catch\n\nThe lint bullets implied the pinned rules detect broken imports — ruff\nnever imports anything, so an unresolvable import passes the lint and\nonly fails at execution. Say which gate catches what.",
          "timestamp": "2026-08-19T19:38:02+12:00",
          "tree_id": "bddd74db56de4b32538e4ad037fe38246d092c1d",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/a61ed0032da0e2aae3248a46f65517986646f436"
        },
        "date": 1787125676625,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.926,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.446,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.151,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 53,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.91,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 39.14,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.455,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2197.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.779,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 48.1,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 45.67,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.529,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3954.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.887,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 592.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.68,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.563,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4243.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 119.381,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 837.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.07,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "49699333+dependabot[bot]@users.noreply.github.com",
            "name": "dependabot[bot]",
            "username": "dependabot[bot]"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "1b7e7103f28a1c5414e80de5709b4b39175f31a8",
          "message": "chore(deps): bump the github-actions group with 2 updates (#123)\n\nBumps the github-actions group with 2 updates: [google/osv-scanner-action/.github/workflows/osv-scanner-reusable-pr.yml](https://github.com/google/osv-scanner-action) and [google/osv-scanner-action/.github/workflows/osv-scanner-reusable.yml](https://github.com/google/osv-scanner-action).\n\n\nUpdates `google/osv-scanner-action/.github/workflows/osv-scanner-reusable-pr.yml` from 2.3.8 to 2.5.0\n- [Release notes](https://github.com/google/osv-scanner-action/releases)\n- [Commits](https://github.com/google/osv-scanner-action/compare/v2.3.8...v2.5.0)\n\nUpdates `google/osv-scanner-action/.github/workflows/osv-scanner-reusable.yml` from 2.3.8 to 2.5.0\n- [Release notes](https://github.com/google/osv-scanner-action/releases)\n- [Commits](https://github.com/google/osv-scanner-action/compare/v2.3.8...v2.5.0)\n\n---\nupdated-dependencies:\n- dependency-name: google/osv-scanner-action/.github/workflows/osv-scanner-reusable-pr.yml\n  dependency-version: 2.5.0\n  dependency-type: direct:production\n  update-type: version-update:semver-minor\n  dependency-group: github-actions\n- dependency-name: google/osv-scanner-action/.github/workflows/osv-scanner-reusable.yml\n  dependency-version: 2.5.0\n  dependency-type: direct:production\n  update-type: version-update:semver-minor\n  dependency-group: github-actions\n...\n\nSigned-off-by: dependabot[bot] <support@github.com>\nCo-authored-by: dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>\nCo-authored-by: Matt Wright <1277725+mrmattwright@users.noreply.github.com>",
          "timestamp": "2026-08-21T15:57:38+12:00",
          "tree_id": "1b77f2ffc0fe3b0fa123ce68ba7ca7bb58e145a5",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/1b7e7103f28a1c5414e80de5709b4b39175f31a8"
        },
        "date": 1787285218486,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.944,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.791,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.157,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 51,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.996,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 38.19,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.454,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2202.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.153,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 44.39,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.524,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3962,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.396,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 609.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.5,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.506,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4254.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 116.618,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 857.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 4.96,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "5a2d4fa1ee4603f5fe9f84b9ba11e55fcbaf83a5",
          "message": "fix: the docs tell the truth — GSP-128 batch (runner point_id, L2 data, skill examples, nits, pickle wire) (#148)\n\n* fix(cli): auto-detect point_id as a policy-ID column (GSP-134)\n\nEvery tutorial model-point file names its ID column point_id, but the\nrunner's auto-detect candidates only knew policy-flavoured names — so\nall seven documented run-single-policy commands failed unless the user\nadded --policy-id-column. point_id joins the candidates ahead of the\ngeneric id, so a frame carrying both resolves to the domain name.\n\nServes Meet-you-where-you-are: the documented commands now run as\nprinted against the data shapes we ourselves ship.\n\n* fix(tutorials): L2 lapse tables cover the timeline they project (GSP-135)\n\nprojection.set materialises months 0..n inclusive — the n+1 boundary —\nbut step 03's lapse table stopped at month 11 (12-month projection) and\nstep 04's at month 23 (24-month projection), so both steps crashed on\ntheir own documented 'uv run python model.py' with a lookup miss at the\nboundary month. Each table gains its boundary month at the flat ultimate\nrate, the READMEs' row counts and month-list claims move with the data,\nand Tutorial Smoke now runs both steps so data/model drift goes red in\nCI instead of in a reader's terminal.\n\nThe crash itself is Sharp-knives working as designed (on_missing raises\nrather than silently NaN-ing) — the data was lying, not the lookup.\n\n* docs(skills): four model-building examples now run as printed (GSP-136)\n\nEach crashed verbatim, proven by execution in the 2026-08-20 skills\nsweep, and each fix was re-executed before landing:\n\n- from_par_rates example used non-contiguous tenors, violating the\n  constraint stated two lines below it — now 1..10 annual.\n- fit_svensson example passed 5 knots against a 6-parameter form —\n  now 6, with the >=6 constraint stated inline.\n- accumulate(multiply=1.0) scalar shorthand documented in three places;\n  the kernel requires a list-shaped multiply — all three now build the\n  ones from the flow column and say why. The neighbouring\n  '.list.cumsum()' claim fell to the same execution check (no such\n  attribute) and is corrected alongside.\n- The select-ultimate snippet imported TableBuilder but called Table —\n  imports now match the calls.\n\nA new claims-as-tests module executes the fenced code straight out of\nthe markdown (the #114 pattern), including a pin that scalar multiply\nstill raises — if the kernel starts broadcasting it, the caveats become\nfiction and the suite says so. The recursive-patterns relative link to\ngaspatchio-docs also gains its missing '../' (GSP-137 checklist item)\nsince the surrounding lines were already under edit.\n\n* docs: six documentation nits — paths, ladder numbering, stale names (GSP-137)\n\nAll pre-existing, all verified against the tree before fixing:\n\n- Discovery's CLI reference pointer now names the real path\n  (bindings/python/docs/cli-knowledge-command.md).\n- The extending skill and its performance ladder disagreed on level\n  numbering (SKILL said Rust=L6/accessors=L4-5; the ladder's headers\n  and all four decision examples say Rust=L4, column=L5, frame=L6).\n  The ladder's internally consistent numbering wins — SKILL.md's four\n  mentions and the ladder's one self-contradicting table row move to it.\n- Non-canonical skill names in prose (gaspatchio-discovery,\n  gaspatchio-building, gaspatchio-reconciliation, extending-gaspatchio)\n  now use the canonical directory names the routing table teaches.\n- Stale 'gaspatchio-core' repo naming in AGENTS.md's contributor half\n  and the accessor template — the repo is gaspatchio/gaspatchio and the\n  import is gaspatchio (copilot-instructions regenerated).\n- tutorials/README's directory tree claimed a level-5 README.md and\n  charts.py that do not exist and missed the 05-stochastic step — the\n  tree now matches the tree.\n- L3-typed step 07's run block used a source-tree path; it now follows\n  the tutorial/... convention every sibling step documents.\n\n* docs(rollforward): the kwargs wire is pickle, not JSON (GSP-138)\n\nTwo docstrings in the lowering pass described plugin_kwargs as\nJSON-serialisable. The dict actually crosses the plugin boundary as\npickle protocol 5 — Polars pickles plugin kwargs and the Rust kernel\ndeserialises them via serde into RollforwardKwargs — and JSON appears\nonly in the fingerprint path's canonical form. The serialization\ncontract is exactly what an extender must get right, so the docstring\nnow states the real one. Divergence #7 from the rollforward deep-read;\nthe remaining six carry roadmap verdicts under GSP-131.\n\n* fix(tutorials): the L2 truth cluster and step-07 command the review caught\n\nReview round on the batch (15 verified findings; this commit takes the\ntutorial half). The serious ones were mine: the step-04 sentence this PR\nintroduced conflated duration_mth_t with af.month — duration counts from\nISSUE, so only a valuation-date policy sees [0..24]; POL003 (issued 22\nmonths earlier) sees [22..46] and matures at projection month 2. That\nalso fell the neighbouring pre-existing lies, all fixed against executed\nvalues: 'full 24 months of cash flows' (POL002 contributes months 0–16,\nPOL003 months 0–1), the 'high claims' misattribution of POL003's small\npv_net_cf (claims ~25.6 vs ~231.9 commissions — the driver is maturity\ntruncation), the phantom '20' maturity_month, and every remaining\n[0..23]/(0–11) range in both steps' READMEs and models.\n\nThe step guard moves to where it runs locally too: both step models now\ncarry expected_output.txt and tests/skills/test_tutorial_outputs.py\ndiffs them (numeric drift reds, not just crashes — the CI loop's comment\nnow claims exactly what it delivers). Step-07's run command is restored\nto a form that works from a repo checkout — its only real audience,\nsince tutorial init never ships steps. The tutorials README tree now\nmatches the tree: typed L3, 07-rollforward, reconcile_full, benchmark,\nstress. The point_id test docstring no longer overclaims 'every'\ntutorial (the L2 steps use policy_id).\n\n* docs(skills): a running balance is a cumulative sum, not an accumulate incantation\n\nThe review's best catch: af.x.cum_sum() is a first-class proxy method\nthat applies within each policy's list, and its own docstring names\nrunning balances as a use case — so the three sites that taught\nmultiply=flow*0.0+1.0 now teach the closed form instead\n(initial + flow.cum_sum(), verified equal to the kernel result). That\nalso retires the NaN-poisoning hazard the ones-vector carried: a null\nor NaN in the flow no longer infects the multiplier. accumulate() keeps\none canonical statement of its list-shaped multiply constraint, where\nthe method is actually taught.\n\nThe guards tighten to match their stated guarantee: the scalar-multiply\nscan now catches multiply=1 / 1.0 / pl.lit(1.0) across every skill\nmarkdown file (multiply=1 raises the identical ComputeError, verified),\nand the fence extractor adopts the evals oracle grammar (case-insensitive\ntag, CRLF, trailing whitespace) with a keep-in-sync note. The\nbroadcast-vs-better-error framework question is out-scoped to GSP-156.",
          "timestamp": "2026-08-21T20:27:54+12:00",
          "tree_id": "19652f0d276e1e467e31203f425a52f83ff4ee62",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/5a2d4fa1ee4603f5fe9f84b9ba11e55fcbaf83a5"
        },
        "date": 1787301425752,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.903,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.458,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.143,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 55.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.676,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 39.69,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.453,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2207.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 19.871,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 50.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 43.87,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.541,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3935.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 15.716,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 636.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.18,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.744,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4211.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 115.71,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 864.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 4.87,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "4c897e0500e7fb0e2d944b9c7f9344ca25beaf39",
          "message": "chore(deps): bump transitive h2 0.4.12 → 0.4.16 for RUSTSEC-2026-0258 (#149)\n\nThe scheduled Security Scan went red on 2026-08-21 when the advisory\npublished — h2 reaches us only through object_store ← polars's cloud\nreaders, a path gaspatchio never exercises (local parquet/CSV only),\nbut unlike the quick-xml pair the fixed version is inside our semver\nrange, so the honest remediation is the bump, not a filter entry.\nLockfile-only change; cargo check clean.",
          "timestamp": "2026-08-22T09:45:14+12:00",
          "tree_id": "d31c34a5c3b23fa96438426053ac613dab43f507",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/4c897e0500e7fb0e2d944b9c7f9344ca25beaf39"
        },
        "date": 1787349298207,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 2.014,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.255,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.144,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 55.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.809,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 40.34,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.46,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2173.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.313,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 44.16,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.563,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3901.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 17.206,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 581.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.71,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 24.044,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4159,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 120.479,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 830,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.01,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "2c96d1a7f0cede444da413eacf43267ec54cb463",
          "message": "chore(lint): tier 1 config truth — CPY001 matches the SPDX convention, tests ignores match enforcement (#150)\n\nTwo config-only changes (GSP-148), zero code edits. All 510 Python files\ncarry REUSE-style SPDX-FileCopyrightText headers, but CPY001's default\npattern doesn't recognise them — 557 findings against fully-compliant\nfiles, and a genuinely missing header invisible in the noise. notice-rgx\nnow matches the real convention; the residue is zero, so the rule is a\nworking local gate. The tests tree adds D101/D102/D103/PLC0415 to its\nignores — test names are the documentation (the tests/rollforward block\nalready said so) and per-test local imports are deliberate; D100 stays\nenforced because a module docstring in a test file is worth writing.\n\nFindings: 7134 -> 5928. Every remaining finding is one we'd accept a\npatch for, which is what makes tiers 2-4 measure real debt.",
          "timestamp": "2026-08-22T16:23:27+12:00",
          "tree_id": "adf9e943bbc46d3b693a17f22e091ec88b990894",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/2c96d1a7f0cede444da413eacf43267ec54cb463"
        },
        "date": 1787373087679,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.604,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.596,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.115,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 69.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 4.654,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 40.47,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.355,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2816.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 16.351,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 61.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 46.06,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.916,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5219.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 13.666,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 731.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 7.13,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 17.938,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 5574.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 98.432,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 1015.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.49,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "67f07b65913e088b880c231b571863bf003ab848",
          "message": "chore(lint): tier 2 — apply the safe autofixables, driven to the fix/format fixpoint (#151)\n\nOne ruff check --fix pass (safe fixes only; the 1,393 unsafe-fixables are\ndeliberately untouched) on top of tier 1's config: 1,730 fixes across 55\nrule families, 5,928 findings -> 4,200, zero safe fixes remaining. The\nfix set was driven to a joint fix/format fixpoint: 15 files the fixer\nmade format-dirty were formatted; pre-existing format debt shrank 164 ->\n156 files and the tier-3 sweep stays untouched.\n\nThree fixer-vs-reality conflicts resolved by hand, each with the intent\nnow stated in place so it cannot be 'fixed' away again:\n\n- test_excel_round: F401 replaced the import inside pytest.raises with\n  pass — the import IS the assertion (the dead plugins.round wrapper\n  must stay gone). Restored with noqa and a comment.\n- _dispatch_autopatch: B010 rewrote the deliberate setattr of __dir__\n  into direct method assignment — runtime-identical, but mypy rejects\n  method-assign and stubtest then refuses the whole package. Reverted\n  with the reason documented.\n- D413 retired to extend-ignore: its fix and docstring-code-format\n  oscillate forever (proven — fix 28, format strips 3 files, repeat).\n  The formatter wins, same policy as COM812.\n\nSuite: 3064 passed, 0 failed on this tree (GSP-149).",
          "timestamp": "2026-08-23T16:58:48+12:00",
          "tree_id": "310f5639712f279d2096c46ab6923547b443ebfc",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/67f07b65913e088b880c231b571863bf003ab848"
        },
        "date": 1787461622114,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 3.096,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 5.053,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.113,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 70.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.329,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 47.16,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.317,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3154.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 17.061,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 58.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 53.82,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.66,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 6024.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 14.09,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 709.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 8.49,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 15.166,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6593.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 107.843,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 927.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 7.11,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "31ce4a5922248675f3d4612a290be607d92b439b",
          "message": "fix(tutorials): GSP-129 batch — jagged reconcile index, orphaned benchmark, L5 mortality wiring (GSP-139/140/141) (#152)\n\n* fix(tutorials): jagged-safe time index in L4 reconcile; drop orphaned L5 benchmark\n\nreconcile_full.explode_gaspatchio built its time index as\nrange(list_len) * n_points from row 0's list length — misaligned for\nevery policy on a jagged timeline (GSP-139). The index now comes from\neach row's own list length via int_ranges, exploded together with the\ndata columns so polars enforces per-row alignment.\n\nlevel-5-scenarios/benchmark.py benchmarked against\ntutorial/level-5-scenarios-typed, a directory that has never existed in\nthis repository (GSP-140) — the script never ran here and never could.\nDeleted rather than retargeted: its sole purpose was the typed/untyped\ncomparison, and git history keeps it if a typed variant ever lands.\n\n* fix(tutorials): wire ultimate rates into L5 mortality; honest single-model perf stress\n\nThe L5 model declared structure='select_ultimate' (clamp duration at\nselect_period=25) but built its Table from mortality_select.parquet\nalone, which stops at duration 24 — any projection past the select\nperiod looked up a key that does not exist, while the shipped\nmortality_ultimate.parquet sat unwired. The ultimate rates now merge in\nas the duration-25 clamp rows (GSP-141's 63-row lookup miss). Baseline\nbehaviour is untouched: durations below 25 never probe the new rows.\n\nperf_scaling.py is rewritten around what actually exists: its 'typed vs\nuntyped' comparison resolved both model paths to the same file (the\ntyped variant was never imported into this repository), so it\nbenchmarked the model against itself. Now a single-model stress. Policy\nterms are capped at the mortality table's limiting age minus entry age,\nread from the table itself, so the 1200-month grid stress demonstrates\nthe AGENTS.md coverage rule instead of violating it. The dead branch\nlabel is gone from the report header; 80M/Phase-4B mislabels corrected\nto the actual 82M.\n\nAll CI-mode variants run: baseline 1k (0.27s) and 10k (0.88s), the\npreviously-crashing 1200M variant (0.59s), calendar fast/slow paths.",
          "timestamp": "2026-08-23T17:53:44+12:00",
          "tree_id": "dec1f0b451947a73180808e6394416df065a41e5",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/31ce4a5922248675f3d4612a290be607d92b439b"
        },
        "date": 1787464911558,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.658,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.87,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.124,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 64.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 4.809,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 38.78,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.316,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3164.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 17.009,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 58.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 53.83,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.667,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5998.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 14.139,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 707.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 8.48,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 15.27,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6548.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 108.589,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 920.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 7.11,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "85f39fad53f18107883fba3b5256a0166e2babbd",
          "message": "fix(docstrings): harness robustness — kill timed-out ruff, stdout-first parsing, message-based E999 (#153)\n\nlint() now guarantees the ruff child is dead and reaped on every path\nout of communicate(): TimeoutExpired documentedly leaves the child\nrunning, and each escaped timeout leaked one process for the rest of\nthe pytest run — a long doctest run leaked enough to exhaust the\nper-user process table and stop the machine forking (GSP-154, observed\nlive twice on 2026-08-23). The timeout is injectable so the kill path\nis testable.\n\nDiagnostics parse stdout first: --output-format json pins findings to\nstdout, and the old stderr-first order returned tool chatter while\ndropping real diagnostics — a failing snippet could read as clean\n(GSP-152). Syntax errors classify by message when the code is missing\nor unrecognised rather than by matching code literals — ruff 0.11.x\nshipped null-code SyntaxErrors that dodged the E999 contract (GSP-153).\n\nThe four sibling tests carrying the dead except-ImportError skip\n(lint() reports a missing ruff as an issue string, never raises) now\nkey their skip off the issue text, the #146 pattern (GSP-155). Three\nregression tests pin the new behaviours: a timed-out child leaves no\nprocess behind, stdout diagnostics survive stderr noise, null-code\nSyntaxErrors format as E999.",
          "timestamp": "2026-08-23T18:05:01+12:00",
          "tree_id": "29d8c118b1fd37b452e60cdb79da67e61c1e93ba",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/85f39fad53f18107883fba3b5256a0166e2babbd"
        },
        "date": 1787465674060,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.894,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.028,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.149,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 53.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.767,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 38.7,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.46,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2173.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.253,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 44.03,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.515,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3976.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.105,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 620.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.4,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.406,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4272.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 118.699,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 842.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.07,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "030b7e54e355a35c58368290a12751f615b5591b",
          "message": "docs(spec): shipped-truth pass on the rollforward v2 design (#154)\n\nThe GSP-131 verdict sitting ruled amend-spec on four divergences; this\nrecords the shipped Phase-1/2 contracts in the document that promised\notherwise. Rates apply as quoted — dt-threading is arc-deferred with an\naddendum and three inline notes (GSP-142). Cross-state reads are the\nvalidated 'state@point' string form, with typed .at() arc-deferred as an\nadditive successor (GSP-146). Apply's evaluability is an unresolved\nv1-vs-v2 contradiction routed to arc, the kernel's loud refusal standing\nuntil the ruling (GSP-143). The 4.9 worked example and its explain()\nrendering now show the materialise-first pattern the shipped validator\nenforces (GSP-145).",
          "timestamp": "2026-08-23T18:19:10+12:00",
          "tree_id": "5e7d7403165ecd26b3a492e7d927207f89a8cf1f",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/030b7e54e355a35c58368290a12751f615b5591b"
        },
        "date": 1787466525264,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 3.639,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 4.494,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.128,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 62.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 6.297,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 49.2,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.356,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2809,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 18.973,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 52.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 53.29,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.861,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5373.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 15.8,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 632.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 8.49,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 17.126,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 5839.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 122.347,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 817.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 7.14,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "a372d310c58ba9529381ec3b84297c5d3c68746d",
          "message": "feat(projection): accumulate() broadcasts scalar multiply/add to the sibling timeline (GSP-156) (#155)\n\n* feat(projection): accumulate() broadcasts scalar multiply/add to the sibling timeline\n\ninitial= has always accepted a scalar; multiply= and add= refused with a\nkernel error naming the constraint but not the fix — the natural\nspelling accumulate(multiply=1.02) died at collect (gh#128, GSP-156).\nA scalar has no period axis of its own, so it now borrows the sibling\nlist's per-row lengths via repeat_by — jagged-safe, since each policy's\nown timeline sets its repetition count, and the same normalisation\nseam the #60 broadcast fix proved. The Rust kernel's List contract is\nuntouched; the boundary normalises, the kernel stays strict.\n\nTwo scalars leave no timeline to infer, so that refusal stays — but now\nteaches: the error names the growth-free closed form\n(initial + flow.cum_sum()) instead of dead-ending. Shape detection\nroutes through resolve_shape(), the same oracle the excel.round gate\nuses; unknown shapes pass through to the kernel's check unchanged.\n\nCloses gh#128.\n\n* fix(projection): resolve string-named siblings via their expression; unwind the skills tripwire\n\nGreptile's P1 on #155 was right and the review tests were not: a bare\nstring is deliberately ambiguous to resolve_shape(), so a scalar paired\nwith add='net_flow' skipped the broadcast and died at the kernel — the\ndocstring's own example, which the docstring harness nonetheless\nreported green (harness blind spot, tracked separately). Strings are\ncolumn names in this signature, so their shape now resolves from the\nconverted pl.col expression; a regression test pins the exact spelling.\n\nThe GSP-156 unwind map was also real: the repo-root skills-claims suite\ncarried the deliberate tripwire (test_scalar_multiply_still_raises) and\nthe two reference passages teaching the old constraint. Both references\nnow state the broadcast (and keep steering the growth-free case at\ncum_sum); the tripwire asserts the broadcast instead, and the\nidentity-multiply documentation guard survives as a style rule.\n\nThe broadcast decision moved to _broadcast_accumulate_operands — the\nstring branch tipped accumulate() over the complexity threshold, and\nextraction beats noqa-stacking.",
          "timestamp": "2026-08-23T19:29:49+12:00",
          "tree_id": "e1e139918afa2585823bbdabdd942e6389f5e1c8",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/a372d310c58ba9529381ec3b84297c5d3c68746d"
        },
        "date": 1787470771405,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 2.755,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.033,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.133,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 60.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.898,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 44.35,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.37,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2702.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.203,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 54.6,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.943,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5146.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 17.166,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 582.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 8.83,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 18.001,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 5555.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 130.472,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 766.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 7.25,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "03406f74d9d047f6791799e54b4d6794ef2a13b4",
          "message": "chore(release): 0.9.0 — one name, and the surfaces meet you halfway (#156)\n\nThe import is the package name (gaspatchio_core stays as a deprecated\nalias until 1.0), accumulate() broadcasts scalar multiply/add,\ncumulative_survival() accepts survival-shaped input, and the\ntruth-telling season lands: docs, tutorials, the v2 spec, and the\ndocstring harness all describe the framework that ships. Version bumped\nin both crates, the Python project, and both lockfiles; the changelog\npromotes and curates the 26 commits since v0.8.2.",
          "timestamp": "2026-08-23T19:57:46+12:00",
          "tree_id": "60caa03e72850c09279eb1659b11fc9bf7fbd7d2",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/03406f74d9d047f6791799e54b4d6794ef2a13b4"
        },
        "date": 1787472357280,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 2.928,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.819,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.112,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 71.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.114,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 45.66,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.284,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3521.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 15.532,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 64.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 54.69,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.508,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 6631.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 13.975,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 715.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 9.27,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 14.879,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6720.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 99.167,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 1008.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 6.66,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "03406f74d9d047f6791799e54b4d6794ef2a13b4",
          "message": "chore(release): 0.9.0 — one name, and the surfaces meet you halfway (#156)\n\nThe import is the package name (gaspatchio_core stays as a deprecated\nalias until 1.0), accumulate() broadcasts scalar multiply/add,\ncumulative_survival() accepts survival-shaped input, and the\ntruth-telling season lands: docs, tutorials, the v2 spec, and the\ndocstring harness all describe the framework that ships. Version bumped\nin both crates, the Python project, and both lockfiles; the changelog\npromotes and curates the 26 commits since v0.8.2.",
          "timestamp": "2026-08-23T07:57:46Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/03406f74d9d047f6791799e54b4d6794ef2a13b4"
        },
        "date": 1787543550739,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.857,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.904,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.137,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 58.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.616,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 40.99,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.442,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2262.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 19.415,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 51.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 43.93,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.43,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4115.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.516,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 605.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.8,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 22.72,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4401.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 121.21,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 825,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.33,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "03406f74d9d047f6791799e54b4d6794ef2a13b4",
          "message": "chore(release): 0.9.0 — one name, and the surfaces meet you halfway (#156)\n\nThe import is the package name (gaspatchio_core stays as a deprecated\nalias until 1.0), accumulate() broadcasts scalar multiply/add,\ncumulative_survival() accepts survival-shaped input, and the\ntruth-telling season lands: docs, tutorials, the v2 spec, and the\ndocstring harness all describe the framework that ships. Version bumped\nin both crates, the Python project, and both lockfiles; the changelog\npromotes and curates the 26 commits since v0.8.2.",
          "timestamp": "2026-08-23T07:57:46Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/03406f74d9d047f6791799e54b4d6794ef2a13b4"
        },
        "date": 1788167419349,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.923,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.424,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.143,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 55.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.751,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 40.22,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.449,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2227.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.202,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 44.99,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.524,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3962,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.397,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 609.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.5,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.695,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4220.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 117.453,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 851.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 4.96,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T20:57:09+12:00",
          "tree_id": "e76fc05d786351604c5d461fbba37bf3405c798f",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1788253590680,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.889,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.407,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.139,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 57.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.415,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 38.96,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.425,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2352.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.153,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 47.42,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.249,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4446.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.676,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 599.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 7.41,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 20.957,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4771.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 124.448,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 803.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.94,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1788767315722,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.904,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.311,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.139,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 57.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 7.184,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.1,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 51.68,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.443,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2257.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 23.652,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 42.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 53.39,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.438,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4101.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 19.713,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 507.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 8.09,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 22.692,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4406.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 143.789,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 695.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 6.34,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1789374218898,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.963,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.503,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.145,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 55.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.882,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 40.57,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.461,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2169.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 21.602,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 46.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 46.86,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.597,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3850.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.675,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 599.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.42,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.712,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4217.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 118.278,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 845.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 4.99,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1789979300744,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.896,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.939,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.156,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 51.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.717,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 36.65,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.446,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2242.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 19.794,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 50.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 44.38,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.48,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4032.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 15.823,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 632,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.38,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.346,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4283.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 116.455,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 858.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 4.99,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1790586820372,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 3.496,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.473,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.135,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 59.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.755,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 42.63,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.381,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2624.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.63,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 48.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 54.15,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.957,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5109.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 17.407,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 574.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 8.89,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 18.011,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 5552.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 130.416,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 766.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 7.24,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1791194132487,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 2.017,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.396,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.151,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 53,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.956,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 39.44,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.459,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2178.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.707,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 48.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 45.11,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.579,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3877.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.852,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 593.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.53,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.464,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4261.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 119.609,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 836.1,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.1,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1791799483835,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 2.924,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 4.658,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.119,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 67.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.725,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 48.11,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.344,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2907,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 18.337,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 54.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 53.31,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.82,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5494.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 15.59,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 641.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 8.57,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 16.401,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6097.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 117.595,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 850.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 7.17,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1792398168043,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.934,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 2.459,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.147,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 54.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.878,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 39.99,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.45,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2222.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.26,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 45.02,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.484,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4025.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.887,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 592.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.8,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 23.179,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4314.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 119.068,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 839.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.14,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1793002835104,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.548,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.254,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.079,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 101.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 3.826,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 2.1,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 48.43,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.241,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 4149.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 13.594,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 73.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 56.41,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.275,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 7843.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 11.259,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 888.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 8.83,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 11.432,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 8747.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 81.108,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 1232.9,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 7.09,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1793614887966,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.285,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.367,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.106,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 75.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 4.345,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 40.99,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.279,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3584.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 15.574,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 64.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 55.82,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.465,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 6825.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 12.968,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 771.1,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 8.85,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 13.287,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 7526.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 94.677,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 1056.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 7.13,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1794220952102,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.683,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.685,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.138,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 58,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 5.612,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 1.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 40.67,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.439,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2277.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 20.128,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 49.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 45.85,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.421,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4130.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 16.319,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 612.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 6.74,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 22.994,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4349,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 118.593,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 843.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 5.16,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1794824762977,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.086,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.18,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.071,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 112.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 3.241,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 2.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 45.65,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.233,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 4291.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 11.87,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 84.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 50.94,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.181,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 8467.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 9.78,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 1022.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 8.28,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 11.377,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 8789.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 76.584,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 1305.8,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 6.73,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1795433633739,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.035,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.121,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.069,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 115.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 3.272,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 2.4,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 47.42,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.211,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 4739.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 11.329,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 88.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 53.69,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.118,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 8944.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 9.376,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 1066.6,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 8.39,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 10.837,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 9227.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 76.54,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 1306.5,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 7.06,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1796042478781,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 1.114,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 1.138,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.073,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 109.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-points",
            "value": 3.416,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 2.3,
            "unit": "points/sec"
          },
          {
            "name": "speedup/8",
            "value": 46.79,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.217,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 4608.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-points",
            "value": 11.87,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 84.2,
            "unit": "points/sec"
          },
          {
            "name": "speedup/1K",
            "value": 54.7,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.159,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 8628.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-points",
            "value": 10.176,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 982.7,
            "unit": "points/sec"
          },
          {
            "name": "speedup/10K",
            "value": 8.78,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 11.277,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 8867.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-points",
            "value": 78.125,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 1280,
            "unit": "points/sec"
          },
          {
            "name": "speedup/100K",
            "value": 6.93,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "ed04404298f8c9b9f372a2cbe5ca0f8177d7fbea",
          "message": "chore(release): 1.0.0 — a model shows its work\n\nThe first stable release of 1.0. It is 1.0.0rc4 with nothing changed in\nwhat a model computes, what a command prints or what an audit file\nholds. Besides the version, it differs from 1.0.0rc4 in two ways:\n\n- The committed documents and fixtures that name the version that\n  produced them say 1.0.0.\n- mypy and pyright report nothing on the package again: type\n  annotations, one comment and two annotated locals, with no change at\n  run time.\n\nThe packages move to gaspatchio 1.0.0 and gaspatchio-jax and\ngaspatchio-viewer 0.1.0; the extras pin them exactly.\n\nThe JAX engine is a preview, and Polars is the engine of record. Its\nresults are tested against JAX 0.11.2, the version its lock file pins.\nA newer JAX, such as 0.12.1, may give results that differ in the last\nbit; they still agree with the Polars engine within the engine's band.\nCHANGELOG.md sets out 1.0 in full under its candidates' headings.",
          "timestamp": "2026-12-05T16:31:26+13:00",
          "tree_id": "c0bdd4888fa1cfa8f40ffb551efcf89b43dd942c",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/ed04404298f8c9b9f372a2cbe5ca0f8177d7fbea"
        },
        "date": 1796441961574,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.701,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.388,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.194,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 41.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 242.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.371,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 5.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 201.8,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 7.07,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.459,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2178.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 284.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.227,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 449,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 268.6,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.85,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.913,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3432.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 672.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.931,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2543.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 886.8,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.35,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 28.247,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3540.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4219.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 25.308,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 3951.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8573.9,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.9,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "e4602d4ae220afbbb9e35a93b9c890214ca2857d",
          "message": "fix(scenarios): a partitioned period fold of an empty batch contributes nothing (#177)\n\n* fix(scenarios): a partitioned period fold of an empty batch contributes nothing\n\nA per-period aggregator partitioned with .over(...) cut each batch's\npartial results into runs with np.r_[True, group[1:] != group[:-1]],\nwhich opens a run at row 0 even when there are no rows. Reading that\nrun's partition keys then gathered row 0 of an empty frame and raised\n\"OutOfBoundsError: gather indices are out of bounds\", losing the whole\nscenario run. A batch has no period rows when every policy holds an\nempty list or the model filters every policy out.\n\nUnpartitioned, the same batch already contributed nothing, and 0.9.0\ndid so partitioned too. The fold now returns before cutting when there\nare no rows.\n\nFixes #175.\n\n* test(scenarios): an empty batch beside a full one leaves the full one's answer\n\nReview asked for the realistic case beside the all-empty one: the model\nfilters one scenario out, so with one scenario per batch one batch is\nempty and the other is not. Before the fix this raised; now the answer\nequals the run whose batch holds both scenarios.",
          "timestamp": "2026-12-06T18:37:31+13:00",
          "tree_id": "474ba7e287edd58a58f42337031d0b0750142202",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/e4602d4ae220afbbb9e35a93b9c890214ca2857d"
        },
        "date": 1796535768669,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.444,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.239,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.106,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 75.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 242,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.709,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 11.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 200.7,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.69,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.238,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 4201.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 284,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.182,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 846,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 267.6,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.97,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.451,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 6891.8,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 673.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.341,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 4271.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 885.8,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.61,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 13.824,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 7233.8,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4173.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 16.106,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 6208.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8572.8,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.17,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "a4e4c4b44c7bf4548f06a2046b59252ca5dd5286",
          "message": "test(scenarios): hold Mean, Variance and Std to the bit across scenario batches (#185)\n\nThe documentation promises every built-in aggregator a bit-identical\nanswer whatever the scenario batch_size. test_batch_equivalence allowed\nMean, Variance and Std a tolerance, and its model gave every scenario\nthe same value, so a fold rounding differently by batch could not have\nshown. Each scenario now scales the book by its own factor, and the\nthree are held to the bit with the rest.\n\nFixes #184.",
          "timestamp": "2026-12-06T19:37:15+13:00",
          "tree_id": "57c897f4b113cc137f6c3758c85e26aff91d3ff9",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/a4e4c4b44c7bf4548f06a2046b59252ca5dd5286"
        },
        "date": 1796539371487,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.505,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.265,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.117,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 68.4,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 240.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.773,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 10.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 201.3,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.61,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.259,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3861,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 282.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.286,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 777.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 268.1,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.97,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.684,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5938.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 675,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.606,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3837.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 886.5,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.55,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 15.943,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6272.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4261.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 17.661,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5662.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8573.4,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.11,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "73763f573712e0f608c53a400d0f91dc653831b4",
          "message": "fix(scenarios): a per-period within=\"mean\" of whole numbers is exact (#178)\n\n* fix(scenarios): a per-period within=\"mean\" of whole numbers is exact\n\nOn the scenario axis a per-period aggregator first reduces each\nscenario's policies at each period by its within. within=\"mean\" over an\ninteger column used Polars' mean, which adds the values as doubles:\n2**63 - 1, -2**63 and 5 averaged to 5/3 where the exact mean is 4/3, and\nevery statistic across scenarios read that figure. The scalar Mean had\nbeen fixed for exactly this input, but two per-period paths kept their\nown copy: the exact fold (PeriodMean, PeriodMax, ...) and the sketch\nfold (PeriodMedian, PeriodQuantile, PeriodCTE).\n\nBoth now take the exact Int128 total beside the count and divide once,\ncorrectly rounded, through one helper, exact_means_of, shared with the\nscalar path's exact_mean. Only integer columns take this path; a float\ncolumn's mean is unchanged.\n\nFixes #176.\n\n* refactor(scenarios): the scalar exact mean reads through exact_means_of\n\nReview noted _fold._with_exact_means repeated the body of the new\nshared helper. It now calls exact_means_of, so the scalar and per-period\npaths divide in one place. No change in what either computes.\n\n* fix(scenarios): an exact mean of a 128-bit column totals it as Python ints\n\nReview on this PR: the exact mean totalled every integer width in\nInt128. A 128-bit column does not fit that: three Int128 values of\n2**126 wrapped to a negative total, so the mean read -2.8e37 for an\nexact 8.5e37, and a UInt128 value of 2**127 raised on the cast. The\nper-period paths gained this with the fix; the scalar Mean had it\nalready, since it shares the helper.\n\n_total_and_count now takes the column's dtype. Columns of at most 64\nbits keep the Int128 total, which none of their values can wrap; a\n128-bit column hands over its group's values, and exact_mean totals\nthem as Python ints. Tests cover Int128 and UInt128 on PeriodMean,\nPeriodMax, PeriodMedian and the scalar Mean.\n\n* fix(scenarios): a mean of a column past i64 is refused, as its sum is\n\nA mean of a 128-bit column answered where a sum of the same column was\nrefused (#180): the mean totalled the column first, and three Int128\nvalues of 2**126 wrapped that total to -2.8e37. The previous commit on\nthis branch totalled such a column as Python ints so the mean came out\nexact; the ruling on #180 is that a mean refuses, as the sum does, so\nthat commit is undone here.\n\nThe refusal that guards a sum now guards a mean too. A Mean, a\nPeriodMean, and on the scenario axis any statistic reduced\nwithin=\"mean\" are refused when the column holds a whole number outside\n[-2**63, 2**63 - 1], in the sum's words with the operation named:\n\"Column 'v' holds a whole number outside the signed 64-bit range, and\nits mean is refused.\" A 128-bit column whose values all fit an Int64 is\nread as one and still answers. The other statistics -- a least,\ngreatest, first or last value, a count -- read values the column holds\nand are left to run.\n\nTests cover both 128-bit types on PeriodMean, PeriodMax and PeriodMedian\nwithin=\"mean\", PeriodMean within=\"max\", the scalar Mean and Max\nwithin=\"mean\", run_aggregated's Mean, and a 128-bit column of small\nvalues answering.\n\n* fix(scenarios): a statistic of counts over a wide column is left to run\n\nOn the scenario axis within=\"count\" counts each scenario's policies, and\nthe statistic across scenarios totals or averages those counts, never\nthe column's values. The refusal of a mean or a sum over a column past\ni64 caught it all the same: Mean(\"v\", within=\"count\") over a column\nholding a 128-bit value was refused, and so was Sum(\"v\",\nwithin=\"count\"), which 1.0.0 refused as well. Both now answer: three\npolicies in each of two scenarios give a mean of 3 and a sum of 6.\n\nThe changelog also names what the refusal costs: a mean of a UInt64\ncolumn holding a value past 2**63 - 1 answered correctly in 1.0.0 and is\nnow refused, as its sum already was.\n\n* test(scenarios): a sum of counts over a column past i64 answers\n\nThe changelog says Sum and PeriodSum with within=\"count\" over such a\ncolumn now answer; the tests covered only Mean and PeriodMean. Both are\nnow held to their total of 6 on Int128 and UInt128.",
          "timestamp": "2026-12-07T08:24:42+13:00",
          "tree_id": "cfb801c7e7cb676eb4f72688a8e68575d8164e3d",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/73763f573712e0f608c53a400d0f91dc653831b4"
        },
        "date": 1796585571945,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.732,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.38,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.188,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 42.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 238.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.272,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 198.4,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.77,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.456,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2193,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 279.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.079,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 481,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 265.3,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.56,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.905,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3442.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 670.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.818,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2619.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 883.6,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.31,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 28.172,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3549.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4255.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 24.76,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4038.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8570.5,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.88,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "a22dc1d07c1164b54e9c5abfd0eacf8839b7e53c",
          "message": "fix(scenarios): refuse a variance or per-period fold of a column past i64 (#188)\n\nA variance and a standard deviation total the column and its squares, in\nthe column's own width. Three Int128 values of 2**126, whose variance is\n0, read -1.0855508365998393e+76 with no warning; their standard deviation\nfailed in isqrt. On the scenario axis, a per-period statistic reduced\nwithin=\"max\", \"min\", \"first\" or \"last\" handed each scenario's value on as\nan i64 and failed in Polars' words where it did not fit.\n\nEach is now refused by name, in the words Sum and Mean over the same\ncolumn already use. A wide column whose values all fit an Int64 answers.\n\nFixes #183.",
          "timestamp": "2026-12-07T09:58:18+13:00",
          "tree_id": "54b0f3a79927bb0fc9a4cff4678dd24d0d98af2b",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/a22dc1d07c1164b54e9c5abfd0eacf8839b7e53c"
        },
        "date": 1796591038441,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.482,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.267,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.123,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 65,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 242.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.77,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 10.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 200.7,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.26,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.254,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3937,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 283.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.321,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 757,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 267.7,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5.2,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.597,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 6261.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 677.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.659,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3760.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 885.7,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.66,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 14.883,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6719.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4220.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 17.198,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5814.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8572.6,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.16,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "9a760e022470708b7e34a207cc891ecbd0476000",
          "message": "fix(projection): refuse a policy with no horizon it can run (#193)\n\n* fix(projection): refuse a policy with no horizon it can run\n\nA policy whose term was null or negative, or whose issue age was null or\npast its maximum age, projected zero periods on a per-policy axis and\ndropped out of every total, or ran the whole shared grid, a horizon\nnobody stated. projection.set() now refuses it, naming the column, how\nmany policies and the first one's row, on either grid and for a schedule\nhanded over as schedule=. A term of zero still lays one boundary and no\nperiod, and a frame with no rows still lays none.\n\nSection 11.1.1 states the refusal; the operation-level count in 11.1.37\nstays for a book written elsewhere, so the published vectors and the\nconformance reader do not move. Tests that pinned the old count assert\nthe refusal, or keep their purpose with a term of zero.\n\nFixes #189.\n\n* fix(projection): a NaN term or issue age is refused as a missing one\n\nA pandas book marks a missing term as NaN in a column of doubles; the\nhorizon is read toward a whole number with NaN as null, so it is counted\nwith the missing ones rather than failing later in Polars' words. An\nexpression until_value is printed as written, not as its repr.\n\n* fix(projection): a NaN horizon in a schedule handed over, and a term too large to count\n\nA per-policy schedule passed as schedule= reads its horizon leniently, so\na NaN term or issue age reaches the refusal as a missing one instead of\nfailing in Polars' cast. A term no whole number of periods holds (1e30)\nwas refused as having no term; the count now says 'or one too large to\ncount', and the counts are set apart with a semicolon.\n\n* fix(projection): find the first row without a column, and keep the lowering strict\n\nThe check added a '_row' column, so a book already carrying one failed\nin Polars' words however good its terms. The first offending row is now\nread with arg_true over the horizon, adding nothing to the frame.\n\nThe per-policy horizon read leniently for every caller, so a rollforward\nor per_policy_period_count_expr() built outside projection.set() would\nhave run an unreadable term for zero periods. Only the refusal reads it\nleniently now; the lowering keeps its strict cast.",
          "timestamp": "2026-12-07T11:13:38+13:00",
          "tree_id": "e94af11279984dbc40df40c1cfadfc6771d357ea",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/9a760e022470708b7e34a207cc891ecbd0476000"
        },
        "date": 1796595997328,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.605,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.335,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.182,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 44,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 242.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.182,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 199.2,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.49,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.422,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2369.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 283.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.95,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 512.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 266.2,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.62,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.62,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3816.8,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 672.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.641,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2746.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884.4,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.39,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 24.952,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4007.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4218.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 23.698,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4219.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8571.1,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.95,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "565c67a52e64f12e56b64b9f1443c16bdb28a70a",
          "message": "docs(scenarios): BatchSnapshot counts the probe batches it folded (#198)\n\nscenarios_done is len(folded), and under batch_size='auto' the search's\nprobe batches fold into the results like any other batch, so they are\ncounted. The docstring said they were never counted, and called the rest\n'real' scenarios.",
          "timestamp": "2026-12-07T11:54:12+13:00",
          "tree_id": "ce34c34eb925117869685909b13dee19c5b2fc0d",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/565c67a52e64f12e56b64b9f1443c16bdb28a70a"
        },
        "date": 1796597952278,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.397,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.225,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.1,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 80,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 238.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.681,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 11.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 198.5,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.81,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.232,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 4310.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 280.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.13,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 885,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 265.3,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.87,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.373,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 7283.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 674.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.153,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 4644.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 883.6,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.57,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 13.209,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 7570.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4242.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 15.144,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 6603.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8570.2,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.15,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "258df0212f875b52d4cdfffad80c56544b67dfd1",
          "message": "docs(scenarios): MaxShock and MinShock take the larger and the smaller (#202)\n\n'Less severe' and 'more severe' each held for one direction of risk only:\nfor lapse down the larger rate is the milder, for mortality the smaller\none is. The docstrings now say larger and smaller, and which is milder by\ndirection.",
          "timestamp": "2026-12-07T12:14:04+13:00",
          "tree_id": "55e54b3a097189a52763e8cab3061657678d9a2d",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/258df0212f875b52d4cdfffad80c56544b67dfd1"
        },
        "date": 1796599970551,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.534,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.289,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.145,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 55.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 242.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.95,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 8.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 200.7,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.55,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.345,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2898.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 285.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.535,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 651.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 267.5,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.45,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.205,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4535.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 673.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.963,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3375,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 885.7,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.34,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.188,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4719.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4216.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 19.17,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5216.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8572.7,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.9,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "8084081a12605bf25f19b477ca48d031291713d0",
          "message": "chore(version): 1.1.0 on main (#192)\n\n* chore(version): 1.1.0 on main\n\nMain still reported 1.0.0, so a wheel built from it could not be told\nfrom the released one, and a practice candidate could not be labelled.\nThe version moves to plain 1.1.0 now, ahead of the remaining fixes: with\nno release-candidate tag, the candidate that passes is the commit tagged.\nThe plugin manifests move with the skills at the release.\n\n* chore(version): gaspatchio-jax 0.2.0, pinned to the core's 1.1.0\n\nThe engine pins the core exactly, and the published gaspatchio-jax 0.1.0\npins gaspatchio==1.0.0, so a build pinning 1.1.0 cannot reuse its number.\nThe engine moves to 0.2.0, and the core's jax extra and both lockfiles\nwith it.\n\n* chore(version): restamp the tiers fixture and the engine's coverage manifest\n\nviewer/fixtures/tiers.json carries this tree's version and a seal over\nits own bytes; engines/jax/coverage.json states the engine's version.\nBoth move with 1.1.0 and 0.2.0.\n\n* chore(version): the conformance index carries the engine's 0.2.0\n\nThe index embeds the JAX engine's coverage manifest whole, and\ntest_the_conformance_index_carries_what_this_manifest_says compares\nthem; its engine_version moves with coverage.json.",
          "timestamp": "2026-12-07T13:58:28+13:00",
          "tree_id": "8118c46ca815a6f1c6b1a859688dbc2d1e7f22df",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/8084081a12605bf25f19b477ca48d031291713d0"
        },
        "date": 1796605441741,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.449,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.25,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.12,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 66.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 241.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.82,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 9.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 198.3,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.83,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.279,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3584.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 284,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.399,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 714.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 265.2,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5.01,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.72,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5814,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 677.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.713,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3686,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 883.4,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.58,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 16.281,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6142.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4252.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 17.099,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5848.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8570.3,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.05,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "af0ce5a71c019bd22d83a17394a0687a760fcbba",
          "message": "fix(schedule): roll each calendar-grid boundary on its own (#205)\n\n* fix(schedule): roll each calendar-grid boundary on its own (#196)\n\nA from_calendar_grid schedule stepped each boundary from the previous\n*rolled* date. Under FOLLOWING a month end rolled into the next month\n(30 Nov -> 1 Dec) was re-anchored to that month's end, so month ends were\nskipped and the grid drifted: from 30 Apr 2025 on the UK calendar it ran\n30 Apr, 2 Jun, 31 Jul, ... 30 Apr 2026 instead of ending 31 Dec 2025.\nThe same drift moved month_start, exact_date and year_end grids under\nevery convention that moves a date (1 Jun 2024 rolled to the 3rd, then\n3 Jul, 5 Aug).\n\nperiod_dates() now builds the unadjusted grid first -- the stepping rule\nand anchor unchanged -- and applies the convention to each date\nindependently. UNADJUSTED grids, and month_end grids under\nMODIFIED_FOLLOWING and PRECEDING, are byte-identical (checked across\n23,040 start/frequency/anchor/calendar/convention combinations).\n\nThe JAX engine and the conformance reader admit only Unadjusted on\nNullCalendar (11.1.37) and refuse every other convention, and no published\nvector encodes an adjusted boundary, so neither moves.\n\nFixes #196.\n\n* docs(changelog): a 1.0.0 file on an affected grid will not replay to the same dates",
          "timestamp": "2026-12-07T14:41:57+13:00",
          "tree_id": "fe19a03ed54be2c5e94a42fd981cd07ea68c6c07",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/af0ce5a71c019bd22d83a17394a0687a760fcbba"
        },
        "date": 1796608148895,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.603,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.328,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.163,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 49.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 240.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.089,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 7.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 201.4,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.68,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.366,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2732.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 282.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.828,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 547,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 268.3,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.99,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.273,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4399.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 674.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.548,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2818.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 886.6,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.56,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.263,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4703,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4254.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 23.076,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4333.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8573.5,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.09,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "1642f8f677f7d6d149a4626b290fcaeacc21ec08",
          "message": "fix(deps): move seven transitive Rust crates past their advisories (#208)\n\nThe scheduled Security Scan fails on main on advisories against crates\nCargo.lock names only transitively. This moves each one that has a fixed\nrelease, with `cargo update -p`, and no direct dependency moves:\n\n  zstd         0.13.3  -> 0.13.6\n  zstd-safe    7.2.4   -> 7.4.2\n  zstd-sys     2.0.15  -> 2.2.0 (Zstandard 1.5.7 -> 1.6.0)\n  rustix       1.0.8   -> 1.1.6 (with linux-raw-sys 0.12.1, bitflags 2.13.2)\n  url          2.5.4   -> 2.5.9 (with idna 1.1.0, form_urlencoded 1.2.3,\n                                 percent-encoding 2.3.2)\n  quinn-proto  0.11.18 -> 0.11.19\n  quinn-udp    0.5.13  -> 0.5.16\n\nThe notices are rewritten from the new lockfile, and one thing in them is\na licence change rather than a version number. The three zstd crates were\nMIT (zstd), MIT OR Apache-2.0 (zstd-safe, zstd-sys); they are now\nBSD-3-Clause, and zstd-sys declares BSD-3-Clause AND BSD-2-Clause. Both\nwere already accepted in about.toml for other crates, and the wheels carry\nthe new texts. zstd-sys no longer ships its MIT and Apache-2.0 files, and\nships Yann Collet's BSD-2-Clause notice for the legacy decoders as a file\nof its own, so the clarification reads that file instead of the notice in\nzstd_v07.c. Yuta Mori's MIT notice in dictBuilder/divsufsort.c is still\ncarried: the crate's declaration does not name it, and the build compiles\nthat file because zstd's default features turn zdict_builder on.\n\nTwo entries in the notices move without a crate of their own moving.\nWith quinn-udp on socket2 0.6.3, cargo resolves hyper-util to it as well,\nso socket2 0.5.10 leaves the extension, and windows-sys 0.52.0, which it\nbrought to x86-64 Windows, is now built for arm64 Windows only.\n\nPart of #203.",
          "timestamp": "2026-12-07T01:50:57Z",
          "tree_id": "7d3928f458fb82b8c72141e47757045bf9babd4b",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/1642f8f677f7d6d149a4626b290fcaeacc21ec08"
        },
        "date": 1796608650712,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.515,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.281,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.144,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 55.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 241.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.937,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 8.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 200,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.51,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.348,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2873.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 283.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.537,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 650.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 266.9,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.42,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.211,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4522.8,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 672.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.945,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3395.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 885.3,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.33,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.111,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4736.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4225.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 19.351,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5167.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8572.2,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.92,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "34a28c2a79051322b8454da570936c1a6dd143f4",
          "message": "ci(jax): compare the current-JAX row within a 1e-12 band; locked stays exact (#209)\n\n* ci(jax): compare the current-JAX row within a 1e-12 band; locked stays exact\n\nThe current row tests the engine on the newest JAX release, and a newer\nXLA rounds a last place differently: on jax 0.12.1, 38 tests failed by at\nmost 3.3e-16 of scale. The ruling: the band is 1e-12 scaled by\nmax(|want|, 1), on the current row only, for finite values only. NaN and\nnull positions, infinities, the sign of a zero, shapes, dtypes, field sets\nand period counts stay exact on both rows, and the locked row stays exact.\n\n- tests/agreement_band.py holds the one house constant (JAX_BAND) and the\n  helper (assert_agrees / disagreement / ratio_holds). The row is read from\n  JAX_ROW, which jax.yml now exports to the test step; unset is locked.\n- The state-graph fold, validate-agrees-with-the-run and every-node tests\n  compare through it; the agreement ratchet reads a ratio against its record\n  within the band on the current row and exactly on the locked row.\n  agreement.json is unchanged.\n- tests/test_agreement_band.py holds the helper to its contract.\n\n* ci(jax): state the band's scale, hold boundary tests exact, refuse a NaN ratio\n\nThe docstring now says the band scales by max(|want|, 1) per value, so below\none it is absolute, and that floor, cap and comparison tests pass band=False.\nA NaN ratio no longer holds on the locked row ('not nan > r' passed it). The\nbanded walk takes a whole number for its float, as the exact walk's == does.",
          "timestamp": "2026-12-07T15:07:30+13:00",
          "tree_id": "222964eef76c3f215e804b0fb772737e453235ec",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/34a28c2a79051322b8454da570936c1a6dd143f4"
        },
        "date": 1796609640520,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.515,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.283,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.143,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 55.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 241.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.93,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 8.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 199.6,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.5,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.343,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2915.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 282.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.537,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 650.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 266.5,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.48,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.197,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4551.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 669.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.893,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3456.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884.8,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.32,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.153,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4727.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4157.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 18.913,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5287.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8571.4,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.89,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "504827894810cd9b62240e4565f1b436beee2cbc",
          "message": "fix(schedule): a per-policy grid refuses a calendar it would not apply (#213)\n\n* fix(schedule): a per-policy grid refuses a calendar it would not apply\n\nSchedule.from_per_policy_grid() lays each policy's boundaries unadjusted,\nbut accepted calendar= and convention= and dropped both. On\nUnitedKingdom() under FOLLOWING, monthly from Saturday 31 May 2025, it\nkept 05-31 and 08-31 where a calendar grid rolls them to 06-02 and 09-01,\nso year fractions and dated cash flows fell on dates the schedule said it\nwould not use, with nothing refused or warned.\n\nIt now refuses a real calendar or a rolling convention by name, and points\nat from_calendar_grid for rolled dates on a shared grid. No calendar,\nNullCalendar() and UNADJUSTED stay accepted: they describe what the grid\ndoes. Applying a calendar to each policy's own boundaries is later work.\n\nRefs #206.\n\n* docs(skills): hold the per-policy grid sentence for the release\n\nThe skill reference describes 1.1.0's refusal, and a skills edit that\nneeds 1.1.0 behaviour lands with the release, beside the plugin version\nbump. The sentence comes back in that pull request.",
          "timestamp": "2026-12-07T22:15:52+13:00",
          "tree_id": "ee937fb931ddfc7cec49191522e43af13f203c5c",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/504827894810cd9b62240e4565f1b436beee2cbc"
        },
        "date": 1796635293024,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.415,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.227,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.109,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 73.4,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 240.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.717,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 11.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 198.1,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.58,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.236,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 4237.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 282.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.195,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 836.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 264.8,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5.06,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.497,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 6680,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 673.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.326,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 4299.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 883.1,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.55,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 13.383,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 7472.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4259.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 15.311,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 6531.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8570,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.14,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "06cc00cd33ff0e51a2b678fc50a6a06cc6603aeb",
          "message": "ci: make the viewer and locked-JAX checks report on every pull request (#211)\n\n* ci: make the viewer and locked-JAX checks report on every pull request\n\nBoth are to be required on main. A required check whose workflow is\npath-filtered never reports on a pull request outside its paths, and the\nmerge then waits for good. So pull_request loses its path filter in both\nworkflows; a small paths job diffs the pull request against its base and\nthe real tests still run only when their files changed.\n\nEach workflow gains one fixed-name gate that always runs: \"Viewer\n(required)\" and \"JAX locked (required)\". It passes when the tests passed,\nor when the pull request touched none of their paths, and fails otherwise,\nincluding when the paths job itself failed. The JAX gate reads the locked\nrow's own job from the run, because the matrix reports one result for both\nrows and the current-JAX row is not required.\n\nA test holds each paths job's patterns to the push filter, so a pull\nrequest cannot test less than a push to main does.\n\n* ci: give the required name to the pull_request run alone\n\njax.yml's push trigger has no branch filter, so a push to a pull\nrequest's own branch runs the workflow a second time on the same head,\ntesting the branch rather than the merge. Both runs reported \"JAX locked\n(required)\", and the ruleset matches a required check by name alone, so\nthe push run's result could stand in for the pull request's. Each gate\nnow carries its required name only on a pull_request run and reports as\n\"... (not a pull request)\" otherwise. viewer.yml filters push to main, so\nit could not collide today, but it takes the same form so a later trigger\nchange cannot reintroduce the clash.\n\nThe JAX gate also reads the locked row across every attempt of the run,\nlatest last, instead of from the current attempt alone, so after \"re-run\nfailed jobs\" a locked row that passed on an earlier attempt still counts.\n\nThe test now checks the gate's name is conditional on the event.",
          "timestamp": "2026-12-07T22:22:12+13:00",
          "tree_id": "06cf369a41e8b4b419a6db98e04de88747a7907d",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/06cc00cd33ff0e51a2b678fc50a6a06cc6603aeb"
        },
        "date": 1796635941650,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.67,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.368,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.191,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 41.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 240,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.315,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 197.1,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.88,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.45,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2222.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 282.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.155,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 464,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 264.1,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.79,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.902,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3445.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 670,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.811,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2624,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 882.3,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.31,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 27.889,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3585.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4272.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 23.865,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4190.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8569.1,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.86,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "0b766d4eca30f6cf4f2a23ec7e7f102e4fdd4725",
          "message": "fix(projection): refuse a horizon too large to count (#215)\n\n* fix(projection): refuse a horizon too large to count\n\nSince #189 the refusal of a policy with no horizon said it covered a term\n\"too large to count\", but a very large term never reached it. A term in\nyears became months in a 64-bit integer that wrapped, so 2**62 years\nprojected one boundary and 2**62 + 1 years twelve months, silently; a\nterm past what a calendar can date, 10**9 months or 10**7 years, panicked\ninside Polars.\n\nA horizon may now run to the year 262,141: Polars dates through 262,142,\nand its date range steps once past the end, so the last year is left for\nthat step at every cadence up to annual. The bound is compared in the\nhorizon's own unit before anything is multiplied, on term_months,\nterm_years, maximum_age and a per-policy schedule=, and a policy past it\nis counted with the missing terms in the #189 words, with one sentence\nsaying where the bound lies. Terms short of it project as before.\n\nRefs #212.\n\n* fix(projection): bound a horizon at the year 9999\n\nThe first bound was the year 262,141, the last Polars can date. A period\ndate past 9999 cannot be read back into Python, a pandas frame or an audit\nsheet, and a shared grid, built in Python, already stops there, so the\nper-policy horizon now ends where every reader of its dates can follow:\nfrom 2024-02-29 that is 95,710 months or 7,975 years. Tests read the dates\nback at the bound on both grids, and count a float term far past it.",
          "timestamp": "2026-12-07T22:41:24+13:00",
          "tree_id": "4b73844d5b82a618ce083506a4fd56877eb8434f",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/0b766d4eca30f6cf4f2a23ec7e7f102e4fdd4725"
        },
        "date": 1796637122148,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.668,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.369,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.19,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 42.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 237.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.295,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 199.2,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.82,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.448,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2232.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 280.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.096,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 477.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 266.2,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.68,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.917,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3428.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 666,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.874,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2581.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884.5,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.33,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 28.042,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3566.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4218.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 24.355,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4105.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8571.6,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.87,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "8725a4595201485769fdcb3f6dc34231c88f60e4",
          "message": "fix(conformance): keep the sign of a zero from floor and ceil (#219)\n\nThe reference reader computed floor and ceil with math.floor and\nmath.ceil, which answer a Python integer, and an integer has no negative\nzero. So ceil(-0.5) read 0 where IEEE, Polars and the JAX engine give\n-0.0, and 1 / ceil(-0.5) read +inf where they give -inf. The step now\nanswers a double and copies the operand's sign onto it; a result that is\nnot nought already has that sign, so nothing else moves. reader.pyz is\nrebuilt from the source with build_kit.py; index.json is unchanged.\n\nRefs #218.",
          "timestamp": "2026-12-07T23:51:55+13:00",
          "tree_id": "eb969bb62655e812870ebbdc8b916f70fe7b04c8",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/8725a4595201485769fdcb3f6dc34231c88f60e4"
        },
        "date": 1796641333239,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.662,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.354,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.183,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 43.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 240.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.213,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 200.3,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.63,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.438,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2283.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 282.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.968,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 508.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 267.5,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.49,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.851,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3507.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 672.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.803,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2629.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 885.4,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.33,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 27.372,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3653.4,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4177,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 25.312,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 3950.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8572.4,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.92,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "dc3c3fb91fe1ac1646c750925a7969a7faccec40",
          "message": "fix(viewer): open every artifact from the dev server's index (#225)\n\n* fix(viewer): open every artifact from the dev server's index\n\nThe dev server's index wrote each artifact's file name into its link's\nhref as it stood. The text was escaped, the href was not, so a name with\n? or # or % reached the server as a different path, and a name with a\ndouble quote ended the attribute and broke the page. The row now builds\nits href from encodeURIComponent; the server already decodes the path\nbefore it looks the name up. The row moves into dev-index.mjs, beside\nthe server, so it can be tested without starting it, and its escaping\nalso covers the double quote.\n\nshots.mjs reads the pages back off the index: it now keeps each href\nencoded for the URL and decodes it for --only and the PNG's file name.\n\nRefs #224.\n\n* fix(viewer): keep shots inside --out, and answer a malformed path with 400\n\nshots.mjs now decodes each link for the picture's file name, so a link\nthat decoded to a path with a separator could name a file outside --out:\nit takes the last segment only. And a hand-typed path with a malformed\npercent escape made the dev server's request handler throw; it is now\nanswered 400, and the server goes on serving.\n\n* fix(viewer): open an artifact whose own name ends in .html\n\nThe server read a trailing .html off every request path as the page\nsuffix, so an artifact named audit#2026.html was looked up as audit#2026:\nits link 404ed, or opened that other artifact. The lookup now tries the\ndecoded name as it stands first, and reads .html as a suffix only when no\nartifact carries it. It moves into dev-index.mjs as artifactAt, which the\nserver calls and the test exercises, so the two cannot drift: x, x.html\nand x.html.html served together each open by their own link.",
          "timestamp": "2026-12-08T00:51:03+13:00",
          "tree_id": "979c2a6f6f2affa168281120de1ec082c8a8088a",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/dc3c3fb91fe1ac1646c750925a7969a7faccec40"
        },
        "date": 1796644616817,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.478,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.266,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.135,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 59.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 242.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.864,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 9.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 201.3,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.4,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.288,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3472.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 285.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.472,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 679.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 268.3,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5.11,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.781,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5614.8,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 676.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.873,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3480.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 886.4,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.61,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 16.666,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6000.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4259.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 19.053,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5248.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8573.1,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.14,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "14233828889f7f66bebe9fa450eb8a957f48c09a",
          "message": "fix(grade): keep the identity export's progress off the terminal (#221)\n\n* fix(grade): keep the identity export's progress off the terminal\n\ngspio grade exports the model's graph to take its identities, and that\nexport logs \"Building calculation graph\" and \"Graph built\" at INFO. The\ncommand line keeps an export's progress off the terminal while a run's\nresults are read, through a log context the grade's export did not carry,\nso a grade wrote two stderr lines that gspio run -o does not. The export\nnow runs inside that context. The key is spelled in the grading module\nrather than imported from the command line, and a test holds the two\nspellings together.\n\nRefs #220.\n\n* test(grade): pin the probe's log level to INFO\n\nAt a caller's LOGURU_LEVEL of WARNING or above the graph's INFO lines\nare dropped with or without the fix, and the test passed proving\nnothing. The probe now runs at INFO whatever the caller's level; under\nLOGURU_LEVEL=ERROR it still fails on the earlier identity step.",
          "timestamp": "2026-12-08T01:06:37+13:00",
          "tree_id": "b23416dd2968bd286ab31b759ca1e46a8048fffe",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/14233828889f7f66bebe9fa450eb8a957f48c09a"
        },
        "date": 1796645607365,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.524,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.292,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.143,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 55.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 239.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.952,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 8.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 198.8,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.66,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.343,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2915.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 282,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.533,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 652.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 265.8,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.47,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.21,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4524.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 669.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.946,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3394.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884.2,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.33,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.165,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4724.8,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4216.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 19.188,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5211.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8570.9,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.91,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "14233828889f7f66bebe9fa450eb8a957f48c09a",
          "message": "fix(grade): keep the identity export's progress off the terminal (#221)\n\n* fix(grade): keep the identity export's progress off the terminal\n\ngspio grade exports the model's graph to take its identities, and that\nexport logs \"Building calculation graph\" and \"Graph built\" at INFO. The\ncommand line keeps an export's progress off the terminal while a run's\nresults are read, through a log context the grade's export did not carry,\nso a grade wrote two stderr lines that gspio run -o does not. The export\nnow runs inside that context. The key is spelled in the grading module\nrather than imported from the command line, and a test holds the two\nspellings together.\n\nRefs #220.\n\n* test(grade): pin the probe's log level to INFO\n\nAt a caller's LOGURU_LEVEL of WARNING or above the graph's INFO lines\nare dropped with or without the fix, and the test passed proving\nnothing. The probe now runs at INFO whatever the caller's level; under\nLOGURU_LEVEL=ERROR it still fails on the earlier identity step.",
          "timestamp": "2026-12-07T12:06:37Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/14233828889f7f66bebe9fa450eb8a957f48c09a"
        },
        "date": 1796646902294,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.415,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.256,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.11,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 72.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 241.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.721,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 11.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 199.2,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.55,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.239,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 4184.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 284.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.227,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 815,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 266,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5.13,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.439,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 6949.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 681.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.341,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 4271.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.63,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 13.507,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 7403.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4264.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 15.339,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 6519.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8571.2,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.14,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "4dca59ec4c20b619897e21febe4af3cbd13981ea",
          "message": "fix(projection): read a horizon written through the frame (#227)\n\n* fix(projection): read a horizon written through the frame\n\nprojection.set(until=\"term_months\", until_value=af.term_months) failed in\nPolars' words (cannot cast 'Object' type), while \"term_months\" and\npl.col(\"term_months\") ran. A column is written af.<name> in every other\nformula, so the one place that refused it was the horizon.\n\nA frame column now reads as its name, as set()'s docstring already says\n\"a column until_value\" does: each policy runs to its own horizon. An\nexpression written through the frame, af.term_years * 12, reads as the\npl.Expr it builds, onto the same shared grid as pl.col(\"term_years\") * 12.\nBoth meet the null, negative and whole-number refusals the other\nspellings meet. A value until_value cannot read at all, such as a list,\nis refused by name, saying the forms it takes, rather than failing later\ninside the query plan. The annotation and the stub take ColumnProxy and\nExpressionProxy, so a type checker accepts the spelling the docs teach.\n\nRefs #200.\n\n* docs(projection): say an expression horizon lays one shared grid\n\nAn expression on a term_* horizon, through the frame or as pl.col(...)\n* 12, lays one grid run to the longest policy: a one-year policy beside a\ntwo-year one gets 25 monthly boundaries, not 13. The docstring and the\nchangelog now say so where the frame spelling is introduced, with the way\nto keep each policy's own horizon -- assign the months to a column and\npass that -- and a test holds both.\n\nRefs #200.",
          "timestamp": "2026-12-08T02:05:45+13:00",
          "tree_id": "a53bed91eae6337d034f8e9ce7b47fee78d99d73",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/4dca59ec4c20b619897e21febe4af3cbd13981ea"
        },
        "date": 1796649236206,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.705,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.383,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.193,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 41.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 238.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.269,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 199.3,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.58,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.461,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2169.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 280.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.087,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 479.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 266.2,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.53,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.935,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3407.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 668,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 4.179,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2392.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884.6,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.42,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 27.221,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3673.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4217.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 26.184,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 3819.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8571.6,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.96,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "dfe4cd236aadcda738cf9805537e4f2d8c91e692",
          "message": "feat(format): refuse an attribute key a core operation does not define (#226)\n\n* feat(format): refuse an attribute key a core operation does not define\n\nA call's attributes are its configuration, and a reader that met a key it\ndid not know accepted the file and ignored the key. On 1.0.0 an added\n\"floor\": 1e9 on projection.accumulate validated with no finding and the\nJAX engine ran it to an unfloored balance: a file a later version wrote\nlost part of its formula on an earlier reader, and nothing said so.\n\nEach core operation's keys are now one table, _semantic/attributes.py,\nbuilt from every key the package emits, every key the lowerings read and\nthe keys of the structural records. A key outside it is refused by name,\nthe operation, the key and its value: by validate_artifact as a finding,\nby the Polars lowering before dispatch, and by the JAX engine's dispatch.\nlookup keeps the refusal it already had, in its own words. An extension\ndomain's operations define their own keys and are not judged. Section 11\nstates the rule and 14.1 records it; no digest moves.\n\nFrom here configuration can be added to an operation as a key: a reader\nthat predates the key refuses the file instead of computing something else.\n\nRefs #199.\n\n* test(format): hold the key table to what 1.0.0 shipped; one finding per key\n\nA file gaspatchio 1.0.0 wrote must still read, so no key it emitted may\nbe refused. attribute_keys_1_0_0.json records every call's keys across\nthe conformance vectors in the published 1.0.0 wheel (26 files, 844\ncalls, 89 operations; the wheel's name and sha256 are in the file), and\na test holds the table to it. A second test does the same over the\nvectors this package ships.\n\nvalidate_artifact now reports each undefined key as its own finding,\npointing at that key, where a call carrying two got one finding that\npointed at the first.\n\nRefs #199.\n\n* fix(format): mortality.at defines on_missing and fill_value\n\nSection 11.1.10 lets a mortality.at node carry its base's miss policy\nunder on_missing, read with 11.1.24's fill_value pairing, and the JAX\nengine's lowering reads both. The key table took mortality.at's keys from\nwhat the Python package emits, which does not yet carry them, so the JAX\nengine refused a node that stated a miss policy before its lowering could\nread it.\n\nBoth keys are in the table, and a JAX test now holds the table to every\nkey each of the engine's 104 lowerings declares, so a key an engine reads\ncannot be missing from it again.\n\nRefs #199.\n\n* fix(format): the key table is the signature schedule, both ways\n\nThe table held six keys no entry in section 11.1 describes: list.get\nnull_on_oob, list.reverse k, to_float saturate, to_integer truncate,\nto_list width and to_text format. Nothing writes or reads them. They were\nrecorded from calls the suite builds to test that those operations refuse\na key, so validation and the JAX engine accepted a key the format does not\ndefine. They are gone, and those six operations take no attributes.\n\nThe signature schedule (11.1.11) also lagged its own sections by four\nkeys, mortality.at fill_value and projection_set issue_age_column,\nstep_years and steps_per_year, and said n_periods was synthetic only where\nthe fixed-step form carries it too. Its rows now list them; no digest\nmoves. Section 11's rule now names the schedule as the list of each\noperation's keys, and a test parses the schedule and holds the table equal\nto it in both directions.\n\nThe six operations' Polars lowerings keep refusing a stray key in their\nown words, as lookup does, beside the generic refusal in validation and\nthe JAX engine.\n\nRefs #199.\n\n* fix(format): judge every call, read a stated miss policy, name the value\n\nThree gaps in the refusal, from review.\n\nValidation judged the calls under a node's expr and a state graph's\nmembers, and not those in a rollforward body: a call among an increment's\noperands, or in the contract boundary, carried an undefined key past it.\nThe check now walks every call in the document, skipping only attrs.\n\nmortality.at now defines on_missing and fill_value (11.1.10), and the JAX\nengine read them, but the Polars lowering ignored them and ran under the\nregistered table's policy: a node stating fill raised on a missing key.\nA stated policy is now passed to the lookup it builds, and fill without a\nnumber is refused by name. Where the node states none, the table's own\npolicy stands, as before.\n\nlist.reverse's own refusal named the key and not the value it arrived\nwith, which section 11 asks for; it now gives both, as the other five\nthat refuse in their own words already did.\n\nRefs #199.\n\n* docs(changelog): mortality.at runs under the miss policy it states\n\nRefs #199.\n\n* fix(format): judge the formulas, not an optional facet\n\nThe undefined-key check walked the whole document to reach a rollforward\nbody, and so walked into facets too. Section 6 has a reader ignore an\noptional facet it does not know, so a third party's call-shaped object\nkept there turned a valid file invalid. The check now walks each node's\nformula roots and its rollforward body, and never a facet; a call in a\nrollforward body is still judged, and a test holds a facet unjudged.\n\nRefs #199.\n\n* fix(format): judge a selection step's call, and hold the walk to the schema\n\nA semi or anti join is recorded as a selection step and replayed\ndirectly to choose the policies, so a key its join call does not define\nwas configuration run without -- and the check did not reach it. The\ncheck's roots now take each selection step's expr beside the node,\nstate graph and rollforward trees.\n\nThat is the fourth holder found one at a time. The schema says where a\ntree may sit, so a test now collects every holder of an expr reference\nin it and holds them to the four the check walks: a fifth fails there\nbefore it can escape the check.\n\nRefs #199.",
          "timestamp": "2026-12-08T04:28:18+13:00",
          "tree_id": "6d5ac71d03733e9d0f93047c877a615b080b8958",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/dfe4cd236aadcda738cf9805537e4f2d8c91e692"
        },
        "date": 1796657647357,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.462,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.253,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.129,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 62,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 242,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.858,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 9.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 200.8,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.65,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.287,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3484.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 284.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.465,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 682.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 267.6,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5.1,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.77,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5649.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 675.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.835,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3527.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 885.9,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.6,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 16.468,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6072.4,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4249,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 17.769,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5627.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8572.7,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.08,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "a147f8f08f3b540fe3479895594925c108e23876",
          "message": "chore(deps): remove unused dependencies and the recipes extra (#217)\n\nlogfire and platformdirs were runtime dependencies that nothing in the\npackage imported, so every install carried them and what they depend on,\nOpenTelemetry, requests and urllib3 among them. Both leave the core's\ndependencies, and the recipes extra (marimo) is removed. The jax extra\nstill installs platformdirs, which the engine uses. altair and\nvl-convert-python stay because the shipped skills chart with them;\nfastexcel and pyarrow stay.\n\nBoth lockfiles are rebuilt by uv 0.12.22, the version CI pins.\npymdown-extensions, reachable only through marimo, has left them, so its\ntwo advisory entries in osv-scanner.toml go too, with the comment that\nintroduced them. The AGENTS.md sentence about Logfire goes with the\npackage.\n\nA test imports gaspatchio in a fresh interpreter and checks that logfire,\nopentelemetry, requests and urllib3 stay out of sys.modules.",
          "timestamp": "2026-12-08T07:21:01+13:00",
          "tree_id": "922ae7a4f4ec1dbff4629e5e33eb07466567a0f0",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/a147f8f08f3b540fe3479895594925c108e23876"
        },
        "date": 1796668111895,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.478,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.352,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.182,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 44,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 226.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.202,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 199.5,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.6,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.441,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2267.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 268.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.02,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 495,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 266.4,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.58,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.853,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3505.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 655.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.798,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2633,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884.6,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.33,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 27.263,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3668,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4165.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 24.63,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4060.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8571.4,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.9,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "d0811151011668e04235f1530c9a65b985ee3411",
          "message": "fix(compare): judge a compiled rollforward's line against its operands (#233)\n\n* fix(compare): judge a compiled rollforward's line against its operands\n\nA line read from a compiled rollforward reads only the compilation, which\nholds no values in any results file, so its agreement scale was its own\nvalues. On a balance whose flows cancel to near zero that scale is near zero,\nand every gap between two engines read indeterminate: a few units in the last\nplace of 17,000.1 and a 1e-6 disagreement alike, in either scope.\n\nThe compilation's own reads are the operands the scale rests on, so they now\nstand in for it, one hop and no further. Where they are all in both files the\nline is decided by the full rule; an operand a file lacks is named as the read\nabsent in the compilation's place, and the line stays indeterminate. A\ncompilation that names no reads, or one read by another compilation, stays out\nof reach itself, and a declared product is still not looked through, since its\noperands would hand an occupancy line its payment amounts as a scale.\n\nSection 11.1.12's paragraph stating this as a known limit now states the\nlook-through; its change entry is under 14.1. The compare report's grammar is\nunchanged.\n\nServes Audit by default: a cross-engine check can now say two engines\ndisagree on the balance an actuary cares about most. No verdict moves to agree\nunless the operands it rests on are in both files.\n\nRefs #230\n\n* fix(compare): a compiled line takes only its own state's operands as its scale\n\nThe look-through replaced a compilation with every column the compilation\nreads. One compilation may carry several balances, so a fund of a hundred\nbeside a fund of a billion took the billion as its scale: run on a model of\nexactly that shape, a 1e-6 gap on the small fund, 1e-8 of its own flows, read\nagree where it had read indeterminate.\n\nThe line is a rollforward.state call naming its state, and the compilation's\nrollforward member states that state's opening tree and every increment that\nmoves it. The columns those trees read now stand in for the compilation, and\nno other state's. Where they cannot be pinned down -- a line that is not a\nstate's balance, an increment reading another state, a tree member other than\na column, literal, call, binary operation or condition, or a column the\ncompilation's reads do not name exactly once -- the compilation stays out of\nreach, as it did before this change.\n\nSection 11.1.12 and its 14.1 entry, and the changelog entry, say so.\n\nRefs #230\n\n* fix(compare): a compiled line's operands include the rules that stop it\n\nA compilation's lapse rule and contract boundary stop every state's balance,\nso they are part of what a line's balance is made of. The look-through to the\nline's own state left both out: a small fund whose machine lapses once the big\nfund beside it falls to nought was judged on its own flows alone, and a gap on\nit read disagree with the big fund's flow absent from the file.\n\nThe contract boundary's tree now joins the state's trees, where a read of\nanother state already keeps the compilation out of reach and its columns join\nthe scale; a lapse rule naming any state but the line's own keeps the\ncompilation out of reach.\n\nRefs #230",
          "timestamp": "2026-12-08T10:03:19+13:00",
          "tree_id": "4e1980604ff94da3d76b381da8ef044ea773158e",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/d0811151011668e04235f1530c9a65b985ee3411"
        },
        "date": 1796677743484,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.325,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.251,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.124,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 64.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 226,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.819,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 9.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 198.6,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.6,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.277,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3610.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 266.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.41,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 709.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 265.2,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5.09,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.716,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5827.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 658.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.738,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3652.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 883.6,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.6,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 16.276,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6144,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4231.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 17.747,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5634.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8570.5,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.09,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "c3b12a1c16d0c8fa97e20831d8b2cab3ed264cf8",
          "message": "feat(list): list.slice keeps a window of each policy's own periods, with head and tail (#235)\n\n* feat(list): list.slice keeps a window of each policy's own periods, with head and tail\n\nA range of a policy's periods -- the first n, a window, the run-off after a\nboundary that differs by policy -- had no core spelling. list.slice was\nrefused and the refusal pointed at polars_native(), which recorded the line\nas an engine fragment, so the model lost its core-only standing and\nvalidate --engine jax refused it.\n\nlist.slice joins the vocabulary as section 11.1.42. The answer is the part\nof the window [p, p + length) inside each policy's own list, p counted back\nfrom that policy's length when negative, or every period to the end with no\nlength: Python's values[p:q] with both ends held to the list, and Polars' own\nlist.slice. A window starting before the list keeps its part inside it, one\npast the end is an empty list. A null list, offset or length answers null; a\nfloat, Boolean or negative literal is refused where it is written, and a\nnegative length read from a column is refused when the plan runs, naming the\ncolumn, because Polars reads it as \"to the end\". head(n) records as\nslice(0, n) and tail(n) as slice(-n, n), so tail(0) is empty.\n\nPolars lowers through its own list.slice, with the null answers stated\nrather than left to Polars, which reads a null length beside a negative\noffset as \"to the end\". JAX gathers each policy's window inside its bucket\nrow and lays a new axis of each policy's own count, registered as a sizing\nso the host settles the width before the program is built; a negative\nlength is the list_slice.length check. The list operand's edge is DIRECT /\nAGGREGATION over the whole run, as list.reverse's, and the offset and length\nare INDIRECT / FILTER, as list.get's position.\n\nSpec: 11.1.42, the 11.1.11 signature row, the 11.2 tier row, section 9's\nedge and window rows, and a 14.1 entry. Kit: vectors/slicing.json, fifteen\nhand-derived cases the reference reader passes, contracts, the rebuilt\nreader.pyz, index and boundary review. JAX: coverage (102 lowered),\nexpectations, the agreement ratchet, a padding witness. The census ceiling\nfor generated expression definitions rises 119 to 122 for the three\ngenerated methods, here and in RATCHETS.md. The window refusal tests become\ntests that the window is declared beside the month condition, which totals\nthe same periods.\n\nServes Meet you where you are and No vendor lock-in.\n\nRefs #229\n\n* fix(list): the advice, examples and tutorial that named the head escape name the declared head\n\nWith list.head and list.tail declared, a line written polars_native().list.head(...) is refused, pointing at the declared spelling. Four places still wrote it: the rollforward kernel's advice for an axis-derived input one boundary too long, the native head and tail vector examples, the level-3 rollforward tutorial step, and the ragged-list suggestion. Each now writes .list.head(n), which keeps the line core, and the advice no longer names the escape's cost. The raw-chain tests on a reserve keep a raw chain through polars_native().list.sort(), which is still undeclared.\n\nRefs #229\n\n* fix(jax): a window's end is cut to the list without a 64-bit sum that wraps\n\nJAX computed a window's end as offset + length, and a length near 2**63 - 1 wrapped that sum negative, so slice(1, 2**63 - 1) answered empty windows where Polars kept each policy's tail. A window opening inside or past the list now keeps the lesser of its length and the cells left after its start, and one opening before the list adds a negative start to a count, which cannot overflow. Tests at the 64-bit edges, for a literal and a per-policy length, hold both engines to one answer, and the kit gains the edge as a vector case.\n\nRefs #229\n\n* test(jax): the edge test names its line's type\n\nRefs #229\n\n* fix(list): head and tail name their own form, and a filter on a window replays on both engines\n\nA head() or tail() called with the wrong arguments raised a bare StopIteration: the refusal looked its operation up by the last part of the identifier, and both record as list.slice. It now matches on the method the namespace answers to, and names head(n) or tail(n). A filter whose condition takes a window -- af.filter(af.x.list.head(2).list.sum() > 0) -- answered on Polars and refused on JAX, which replays the recorded condition over the book: the condition was lowered with no frame, so the window could not see its operand held one value per period. It is now typed against the book's own columns.\n\nRefs #229",
          "timestamp": "2026-12-08T11:43:31+13:00",
          "tree_id": "fb6a830dbfe9761cb1a471edc6ca90a5fac77dc0",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/c3b12a1c16d0c8fa97e20831d8b2cab3ed264cf8"
        },
        "date": 1796683783397,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.376,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.278,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.145,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 55.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 225.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.94,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 8.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 199.2,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.48,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.34,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2941.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 268.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.524,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 656.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 266.2,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.48,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.187,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4572.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 659.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.91,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3436.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884.5,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.33,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 20.935,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4776.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4207.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 19.165,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5217.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8571.3,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.92,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "a947fbaeee3967b1362d5b766d3caecf8f3e69e8",
          "message": "feat(projection): a floor and a cap on accumulate, recorded as projection.accumulate_steps (#237)\n\n* feat(projection): a floor and a cap on accumulate, recorded as projection.accumulate_steps\n\nA reserve zeroized when it turns negative -- a sheet's MAX(0, ...) on every\nrow of a rollback -- and an account value held below a ceiling had no core\nspelling. accumulate's docstring sent a floored rollback to the rollforward\nbuilder run over reversed lists, which takes several lines, holds one floor\nfor every policy, and agrees with the sheet to about 1e-15 rather than bit\nfor bit.\n\naccumulate gains floor= and cap=, each a number, a scalar column or a list\ncolumn. After a period's multiply and add, a state below the floor becomes\nthe floor and one above the cap becomes the cap; the bounded value is what\nthe next period opens with. Both are comparisons, so a NaN step stays NaN, a\nNaN bound leaves the value alone and -0.0 against a floor of 0.0 keeps its\nsign. A null bound loses that period and every later one. A floor above its\ncap is refused at the call for two numbers and when the plan runs for data,\nnaming the columns, the policy and the period.\n\nA call that sets a bound records the new identifier\nprojection.accumulate_steps, with its period as named steps in a `steps`\nattribute (\"multiply add floor\", \"multiply add cap\", \"multiply add floor\ncap\"); one that sets none records projection.accumulate exactly as before,\nso no 1.0.0 record, digest or fingerprint moves. A reader that predates the\nidentifier refuses it by name.\n\nPolars runs a new Rust kernel, accumulate_steps, that applies the named\nsteps in order, each arithmetic step one IEEE operation and each bound a\ncomparison, stepped and never through a closed form. JAX runs the same steps\nin the existing scan, the product held apart before the add reads it and\neach bound a compare and a select, inside the padded-cell guard. Both agree\nto the bit on random jagged books in both directions.\n\nSpec: 11.1.43, the 11.1.11 signature row, the 11.2 tier row, section 9's\nwindow row and a 14.1 entry. Kit: vectors/stepped.json, twelve hand-derived\ncases the reference reader passes, contracts, the rebuilt reader.pyz, index\nand boundary review. JAX: coverage (102 lowered), expectations, the\nagreement ratchet, a padding witness and the accumulate_steps.bounds check.\n\nServes Meet you where you are and Closed-form by default, escalation when\nstate demands it.\n\nRefs #236\n\n* fix(projection): a floor or cap that is not a number gets the recurrence's own refusal\n\nA floor or cap read from a Boolean or text column failed at assignment\nwith KeyError 'floor' (or 'cap'): the table of what each operand holds,\nwhich the type refusal names, had no entry for the two bounds. They now\nhave one, so a Boolean or text bound is refused as a multiplier or addend\nof that type is, naming the bound and the move that makes it a number.\n\nRefs #236\n\n* fix(projection): accumulate_steps claims on JAX exactly what it runs; comments state the rule, not its number\n\nCI found two faults the local subsets skipped.\n\nThe JAX registration declared operand counts of four or five whatever the\nnode's steps named, so a node whose steps named three operands after the\nopening value read as lowered at five operands and was refused when run.\nA registration can now tie its operand count to an attribute,\narity_from_words: the count admitted is one more than the words of that\nattribute, and accumulate_steps ties it to steps. The stepped recurrence's\nshape domain is the plain recurrence's disjunction -- at least one step or\nbound per period -- which one shape set per position cannot state, so it\njoins that exemption in the preflight sweep and its all-per-policy refusal\nis pinned by its own test.\n\nThree comments and a test docstring cited a decision number. They now state\nthe rule itself: a call that sets no bound records the plain recurrence byte\nfor byte as 1.0.0 wrote it.\n\nRefs #236\n\n* fix(projection): a whole-number floor or cap no double names is refused where it is written\n\nfloor and cap take whole numbers as well as decimals, and the recurrence\nruns in doubles. A whole-number column past 2**53 was already refused by\nboth engines when the plan ran. A literal past it -- 2**63 - 1, say -- was\nnot: Polars read it as its nearest double, 2**63, and answered, while the\nJAX engine refused a whole number past 2**53 meeting a double. Both engines\nnow give one answer: the producer refuses such a literal where it is\nwritten, naming the double it would have become.\n\nTests hold the 64-bit edges, 2**63 - 1 and -2**63, for floor and cap, as a\nliteral and as a column, on both engines, and a bound of exactly 2**53 read\nthe same on both. No integer arithmetic is done on a bound in either engine:\neach is read as a double before any step uses it.\n\nRefs #236\n\n* fix(projection): four review findings on the accumulate bounds\n\nA floor above its cap under reverse=True was reported at the reversed index\nand at the kernel's batch row: period 2 of the policy at book row 1 read as\n\"period 0 of the policy at row 1\" from Polars where the JAX engine said\npolicy 1, period 2. The kernel is now told the direction and names the\nperiod in the policy's own order, and names no row, since the row it could\ncount is its batch's; the error report's policy locator gains the bounds\nrefusal and names the policy by its id and book row. A test holds it on a\nbook split into batches of 1,000 rows, under both collect engines.\n\nA NumPy whole number -- np.int64(2**53 + 1), np.uint64(2**63) -- passed the\nrefusal of a bound no double names, which checked Python's int alone, and\nPolars answered its rounding where the JAX engine refused. The check now\nreads any integral value by its value. Tests cover NumPy floors and caps.\n\nThe accumulate docstring's zeroized-reserve note showed\nMAX(0, (V[t+1] + cf) * v), a different timing from what floor=0.0 with\nmultiplier=v, addend=cf computes. It now states MAX(0, v * V[t+1] + cf).\n\nThe reference reader answered a null opening with nulls before reading the\nbounds, while the kernel refused a floor above its cap. Section 11.1.43\nrefuses that invocation whole, at the first period where both bounds are\npresent and the floor is greater, with no exception for a null opening, so\nthe reader now reads the bounds first; a vector holds it.\n\nRefs #236\n\n* fix(errors): a policy with no periods is not blamed for another's bounds\n\nThe bounds refusal's policy locator judged per-policy floors and caps on\nevery row, so a policy with no periods -- which the kernel never steps, so\nits bounds are never read -- was named when its own bounds disagreed, ahead\nof the policy the kernel actually refused. The locator now carries the\nrecurrence's step operands beside the bounds and names only a policy with\nperiods. A test holds it with an empty policy ahead of the refused one.\n\nRefs #236",
          "timestamp": "2026-12-08T14:08:17+13:00",
          "tree_id": "187e2c8e5625a10f381ff24d91e8531b474fa4b6",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/a947fbaeee3967b1362d5b766d3caecf8f3e69e8"
        },
        "date": 1796692489273,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.374,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.276,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.143,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 55.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 227,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.937,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 8.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 199.7,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.55,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.339,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2949.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 269.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.514,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 660.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 266.6,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.47,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.209,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4526.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 658.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.871,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3483.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884.9,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.3,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.166,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4724.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4252.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 18.898,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5291.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8571.7,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.89,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "28c58eb93586390f55e3e9f64f30e35810d560a3",
          "message": "fix(mortality): a read records its table's miss policy where it is not raise, and absence reads as raise (#241)\n\n* fix(mortality): a read records its table's miss policy where it is not raise, and absence reads as raise\n\nA mortality.at read wrote no miss policy, and the Polars lowering, finding none, ran under whatever table was registered under the name while JAX ran under raise, so a read over a table that answers a missing age with NaN or a fill answered on one engine and refused on the other, and the record could not say which it meant. The read now writes on_missing where the table's policy is not raise -- nan, or fill with its fill_value, paired as 11.1.24 pairs them -- and nothing over a table that raises, so that record is unchanged. The Polars lowering reads a read that states no policy as raise. A 1.0.0 audit file written from a NaN or fill table therefore refuses a missing age on 1.1.0's Polars, as it already did on JAX; exporting again writes the policy. The table's fingerprint is unchanged.\n\nRefs #228\n\n* docs(changelog): say which call meets a 1.0.0 mortality read with no policy\n\nA run showed no command reaches it: gspio audit run knows no engine named polars, the JAX engine already refused a missing age on such a 1.0.0 file, and a 1.0.0 file whose filter reads a mortality rate stops earlier, its table not registered in the replay process, with or without this change. The entry now says so, and names the one place the rule applies: lowering a recorded tree directly.\n\nRefs #228",
          "timestamp": "2026-12-08T14:59:12+13:00",
          "tree_id": "0bdcd14f7a17f57066c9ee47ccfc29b85d2af187",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/28c58eb93586390f55e3e9f64f30e35810d560a3"
        },
        "date": 1796695567572,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.407,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.303,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.154,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 51.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 224.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.021,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 7.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 199,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.63,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.351,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2849,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 267.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.676,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 596.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 265.8,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.77,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.251,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4442.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 654.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.092,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3234.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.37,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.248,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4706.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4194.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 20.274,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4932.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8570.9,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.95,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "b8635647f5da270ac11dccc9fdc44ce4f2fb485c",
          "message": "feat(frame): a frame says once when it holds ten earlier versions of per-period columns (#242)\n\n* feat(frame): a frame says once when it holds ten earlier versions of per-period columns\n\nA model that writes one per-period column over and over keeps each earlier\nversion whole until the frame is collected, so an audit export can show\nwhat it held. That is the default and stays so, but it costs one full\ncolumn of memory a pass -- about 37 MB at 20,000 policies by 240 periods,\n1.6 GB after 40 rewrites against 244 MB with retention off -- and nothing\nsaid so.\n\nAt ten retained per-period versions the frame now warns once, naming what\nit holds and the three ways to hold less: af.materialize() between passes,\nActuarialFrame(..., retain_superseded=False), and gspio audit export\n--no-retain-superseded. Only per-period columns count. The check runs only\nwhere a definition was just retained, reads the predecessor's type off the\nschema as last cached without resolving it, so the schema cache is left as\nit was, and a frame derived from one that said it does not say it again.\nNo audit file and no default changes.\n\nServes Optimize for the laptop; Audit by default is unchanged.\n\nRefs #240\n\n* fix(frame): a freeze releases the earlier versions it settled, so they stop counting\n\naf.materialize() collects, and the collect takes every retained earlier version off the frame it hands back, so after a freeze none is held. The count kept them, so a model that already froze between passes was told it held versions it had released: 8 versions, a freeze, then 3 more read as ten. The freeze now clears the count. Tests: a freeze between 8 and 3 says nothing, ten more after a freeze say it once, and a freeze after every pass for 40 passes never says it.\n\nRefs #240\n\n* fix(frame): the retained-versions warning comes after the write, and says what collect keeps\n\nA caller that turns GaspatchioWarning into an error got it in the middle of the tenth write: the plan had changed and the write was not yet recorded, so the frame and its history disagreed. The warning is now raised after the write is applied and recorded, outside the write itself. Its text said the memory was held until the frame is collected, but collect() keeps the earlier versions for the audit export; it now says so, and that only materialize() releases them. The method's docstring and the changelog entry say the same.\n\nRefs #240",
          "timestamp": "2026-12-08T15:38:42+13:00",
          "tree_id": "8ec55e43043dbcd45a8342e6d9bb32a4d063c4e6",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/b8635647f5da270ac11dccc9fdc44ce4f2fb485c"
        },
        "date": 1796697987809,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.491,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.36,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.194,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 41.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 227.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.323,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 199.6,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.82,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.459,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2178.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 269.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.13,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 469.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 266.7,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.64,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.935,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3407.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 659.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.895,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2567.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884.8,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.33,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 28.052,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3564.8,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4225.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 23.801,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4201.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8571.8,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.85,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "bbbc39ca566dc66aaeed216990caa547c8679531",
          "message": "feat(projection): accumulate applies a sheet row's steps in the sheet's own order, with a divide (#239)\n\n* feat(projection): a floor and a cap on accumulate, recorded as projection.accumulate_steps\n\nA reserve zeroized when it turns negative -- a sheet's MAX(0, ...) on every\nrow of a rollback -- and an account value held below a ceiling had no core\nspelling. accumulate's docstring sent a floored rollback to the rollforward\nbuilder run over reversed lists, which takes several lines, holds one floor\nfor every policy, and agrees with the sheet to about 1e-15 rather than bit\nfor bit.\n\naccumulate gains floor= and cap=, each a number, a scalar column or a list\ncolumn. After a period's multiply and add, a state below the floor becomes\nthe floor and one above the cap becomes the cap; the bounded value is what\nthe next period opens with. Both are comparisons, so a NaN step stays NaN, a\nNaN bound leaves the value alone and -0.0 against a floor of 0.0 keeps its\nsign. A null bound loses that period and every later one. A floor above its\ncap is refused at the call for two numbers and when the plan runs for data,\nnaming the columns, the policy and the period.\n\nA call that sets a bound records the new identifier\nprojection.accumulate_steps, with its period as named steps in a `steps`\nattribute (\"multiply add floor\", \"multiply add cap\", \"multiply add floor\ncap\"); one that sets none records projection.accumulate exactly as before,\nso no 1.0.0 record, digest or fingerprint moves. A reader that predates the\nidentifier refuses it by name.\n\nPolars runs a new Rust kernel, accumulate_steps, that applies the named\nsteps in order, each arithmetic step one IEEE operation and each bound a\ncomparison, stepped and never through a closed form. JAX runs the same steps\nin the existing scan, the product held apart before the add reads it and\neach bound a compare and a select, inside the padded-cell guard. Both agree\nto the bit on random jagged books in both directions.\n\nSpec: 11.1.43, the 11.1.11 signature row, the 11.2 tier row, section 9's\nwindow row and a 14.1 entry. Kit: vectors/stepped.json, twelve hand-derived\ncases the reference reader passes, contracts, the rebuilt reader.pyz, index\nand boundary review. JAX: coverage (102 lowered), expectations, the\nagreement ratchet, a padding witness and the accumulate_steps.bounds check.\n\nServes Meet you where you are and Closed-form by default, escalation when\nstate demands it.\n\nRefs #236\n\n* fix(projection): a floor or cap that is not a number gets the recurrence's own refusal\n\nA floor or cap read from a Boolean or text column failed at assignment\nwith KeyError 'floor' (or 'cap'): the table of what each operand holds,\nwhich the type refusal names, had no entry for the two bounds. They now\nhave one, so a Boolean or text bound is refused as a multiplier or addend\nof that type is, naming the bound and the move that makes it a number.\n\nRefs #236\n\n* feat(projection): accumulate applies a sheet row's steps in the sheet's own order, with a divide\n\naccumulate computed one form, state * multiplier + addend. A workbook row in\nanother order -- (V + CF) / (1 + i) * p, or (V * m + a) / d -- had to be\nrefactored into one multiplier and one addend, which rounds differently:\nabout a dozen ulp after 60 steps, and without bound where a multiplier\nexceeds 1 in size. The only bit-for-bit route was to unroll the recursion,\none column per period, at memory that grows with the square of the period\ncount.\n\naccumulate gains divisor= and order=. order names the operations applied to\nthe running value each period, in sequence, each of multiply, add and divide\nat most once; each is one IEEE operation, no fused multiply-add and no\nreciprocal, so the row matches the sheet bit for bit. An operation named\nneeds its operand and an operand given needs its operation, or the call is\nrefused by name; multiplier and addend are optional when order leaves them\nout. Any floor or cap applies after the last operation of the period.\n\nThe record is the stepped identifier this builds on: its `steps` grammar\nwidens to one or more of multiply, add and divide in any order, then the\nbounds. A call in the default order with no divisor and no bound records\nprojection.accumulate exactly as before. The kernel already ran a divide;\nJAX takes it as the guarded division the engine uses elsewhere, padded with\n1 beyond each policy's horizon.\n\nThe docstring's \"Matching a workbook\" paragraph is rewritten: a sheet row in\nanother order is now written with order and matches bit for bit, and the\nunrolled-sweep recipe it described is no longer needed. Spec 11.1.43 states\nthe widened grammar and the order as the sheet's row; the kit gains four\nsheet-order cases and a refusal of a step named twice.\n\nServes Meet you where you are and Sharp knives, no magic.\n\nRefs #238\n\n* test(projection): a divisor that is not a number is refused by name; docstring tests follow the new order\n\nThe divisor joins the recurrence's table of what each operand holds, so a\nBoolean or text divisor is refused as a multiplier of that type is.\n\nThe tests that held the old \"Matching a workbook\" paragraph now hold the\nrewritten one: a row in its own order matches bit for bit, written with\norder= and divisor=, and the warning for a multiplier above 1 in size stays.\nThe two that held the unrolled-sweep recipe go with the recipe, and a test\nruns the divide-first row in its own order against a hand loop to the bit.\n\nRefs #238\n\n* fix(projection): order takes a tuple or list of names, and a type refusal states the order given\n\nTwo review notes on the step order.\n\norder= already accepted a list as well as a tuple, while the docstring and\nthe refusal said tuple. A list of the same names is the same order, so it is\naccepted and now said to be: the annotation is a sequence of names, the\ndocstring reads \"a tuple or a list of names, read the same way\", and the\nrefusal of a bare string or anything else asks for a tuple or list. A test\nholds that a list and a tuple record the same node.\n\nThe refusal for an operand that is not a number opened with the plain\nrecurrence, state[t] = state[t-1] * multiplier[t] + addend[t], whatever order\nthe call gave. It now states the recurrence the call runs, built from its\nsteps: \"(state[t-1] + addend[t]) / divisor[t] * multiplier[t]\", with a sum\nbracketed where a product or quotient reads it and any floor or cap named\nafter the arithmetic. The plain recurrence's refusal keeps its formula.\n\nRefs #238\n\n* fix(projection): accumulate_steps claims on JAX exactly what it runs; comments state the rule, not its number\n\nCI found two faults the local subsets skipped.\n\nThe JAX registration declared operand counts of four or five whatever the\nnode's steps named, so a node whose steps named three operands after the\nopening value read as lowered at five operands and was refused when run.\nA registration can now tie its operand count to an attribute,\narity_from_words: the count admitted is one more than the words of that\nattribute, and accumulate_steps ties it to steps. The stepped recurrence's\nshape domain is the plain recurrence's disjunction -- at least one step or\nbound per period -- which one shape set per position cannot state, so it\njoins that exemption in the preflight sweep and its all-per-policy refusal\nis pinned by its own test.\n\nThree comments and a test docstring cited a decision number. They now state\nthe rule itself: a call that sets no bound records the plain recurrence byte\nfor byte as 1.0.0 wrote it.\n\nRefs #236\n\n* fix(projection): a whole-number floor or cap no double names is refused where it is written\n\nfloor and cap take whole numbers as well as decimals, and the recurrence\nruns in doubles. A whole-number column past 2**53 was already refused by\nboth engines when the plan ran. A literal past it -- 2**63 - 1, say -- was\nnot: Polars read it as its nearest double, 2**63, and answered, while the\nJAX engine refused a whole number past 2**53 meeting a double. Both engines\nnow give one answer: the producer refuses such a literal where it is\nwritten, naming the double it would have become.\n\nTests hold the 64-bit edges, 2**63 - 1 and -2**63, for floor and cap, as a\nliteral and as a column, on both engines, and a bound of exactly 2**53 read\nthe same on both. No integer arithmetic is done on a bound in either engine:\neach is read as a double before any step uses it.\n\nRefs #236\n\n* fix(projection): four review findings on the accumulate bounds\n\nA floor above its cap under reverse=True was reported at the reversed index\nand at the kernel's batch row: period 2 of the policy at book row 1 read as\n\"period 0 of the policy at row 1\" from Polars where the JAX engine said\npolicy 1, period 2. The kernel is now told the direction and names the\nperiod in the policy's own order, and names no row, since the row it could\ncount is its batch's; the error report's policy locator gains the bounds\nrefusal and names the policy by its id and book row. A test holds it on a\nbook split into batches of 1,000 rows, under both collect engines.\n\nA NumPy whole number -- np.int64(2**53 + 1), np.uint64(2**63) -- passed the\nrefusal of a bound no double names, which checked Python's int alone, and\nPolars answered its rounding where the JAX engine refused. The check now\nreads any integral value by its value. Tests cover NumPy floors and caps.\n\nThe accumulate docstring's zeroized-reserve note showed\nMAX(0, (V[t+1] + cf) * v), a different timing from what floor=0.0 with\nmultiplier=v, addend=cf computes. It now states MAX(0, v * V[t+1] + cf).\n\nThe reference reader answered a null opening with nulls before reading the\nbounds, while the kernel refused a floor above its cap. Section 11.1.43\nrefuses that invocation whole, at the first period where both bounds are\npresent and the floor is greater, with no exception for a null opening, so\nthe reader now reads the bounds first; a vector holds it.\n\nRefs #236\n\n* fix(projection): a flag is refused as an operand, and the step grammar's bound is optional\n\ndivisor=False was read as a divisor of nought, since a Python bool is an\nint and the operand checks let a literal number through unexamined;\nfloor=True would have been a floor of one. A Boolean written as any\noperand -- multiplier, addend, divisor, floor or cap -- is now refused\nwhere it is written, as a flag column already is when the formula is\nassigned. Tests cover each operand with True and False.\n\nSection 11.1.43's grammar read as though a bound were mandatory: the\narithmetic \"followed by\" floor, cap or floor cap, every other list outside\nthe entry. That excluded what the producer writes for a reordered call with\nno bound, such as add divide multiply. The bound is now optional in the\ntext, as it already was in the producer, the reader and the JAX engine; a\ntest holds that such a call records its steps alone.\n\nRefs #238\n\n* fix(errors): a policy with no periods is not blamed for another's bounds\n\nThe bounds refusal's policy locator judged per-policy floors and caps on\nevery row, so a policy with no periods -- which the kernel never steps, so\nits bounds are never read -- was named when its own bounds disagreed, ahead\nof the policy the kernel actually refused. The locator now carries the\nrecurrence's step operands beside the bounds and names only a policy with\nperiods. A test holds it with an empty policy ahead of the refused one.\n\nRefs #236\n\n* fix(errors): a refused policy past the report's rows says so, and the plugin wrapper keeps ruff's count\n\nThe error report reads only the first 10,000 rows to find what failed. A\nfloor above its cap at row 271,828 of a 300,000-row book therefore named no\ncalculation and no policy, and did not say the search had stopped short. The\nstepped kernel's refusal is now named past the replay's head by the\noperation that raised it, as a strict read by position already is, and the\nPolicy line says the policy lies past the first rows the report looked at,\nwith the count. A test holds it with the cap lowered so the book stays small.\n\nThe accumulate_steps plugin wrapper took the ruff count over its ceiling, at\n81 against 80: six arguments, and one docstring line past the width. The\nline is rewrapped and the signature carries its reason; the count is 79,\nwith no ceiling raised.\n\nRefs #238\n\n* fix(projection): a Boolean written as accumulate's opening value is refused too\n\nA Boolean literal was already refused as the multiplier, addend, divisor,\nfloor or cap. initial=True was still read as an opening balance of one. It\nis now refused where it is written, in the same words, on every call: the\nplain recurrence's included, which 1.0.0 read multiplier=True or\ninitial=False as 1.0 or 0.0. The JAX engine never meets such a literal,\nsince the producer refuses it before any record is written.\n\nTests cover True and False in each of the six operands, the plain\nrecurrence's three, and that writing 1.0 or 0.0 runs, equal to the bit on\nboth engines. The change log records it under Changed.\n\nRefs #238\n\n* fix(errors): say a refused policy lies past the report's head only on a book longer than it\n\nThe error report took a named calculation with no replay frame beside it as\nproof that the refused policy lay past the first 10,000 rows. That frame is\nmissing whenever the replay reproduces nothing, and on a small book it can\nreproduce nothing for another reason: a filter written after the stepped\nrecurrence leaves the replay a plan in which the failure never runs, and\nthe calculation is then named from the plan alone. On a three-row book the\nreport said the policy lay past row 10,000.\n\nThe hint is now printed only where the book holds more rows than the\nreplay's head, read off each window's baseline and counted no further than\none row past it; otherwise the Policy line is left out and no row is\nclaimed. Tests hold the reproduction on a three-row book under both collect\nengines, the line's gate, and the long book that still gets the hint.\n\nRefs #238",
          "timestamp": "2026-12-08T17:35:59+13:00",
          "tree_id": "0f08d4d28462a4c09945ab17ac927e11b8632160",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/bbbc39ca566dc66aaeed216990caa547c8679531"
        },
        "date": 1796705019704,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.5,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.378,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.193,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 41.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 226.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.343,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 198.9,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.96,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.463,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2159.8,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 268.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.179,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 458.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 265.7,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.71,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.925,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3418.8,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 656.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.951,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2531,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.35,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 28.013,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3569.8,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4231.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 24.605,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4064.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8571,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.88,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "599c7de7889cc019e04157f5f39d63ecaecc8786",
          "message": "fix(projection): accumulate refuses a whole-number operand no double holds (#245)\n\n* fix(projection): accumulate refuses a whole-number operand no double holds\n\nA whole number outside [-2**53, 2**53] written as accumulate's multiplier\nor addend was rounded to the nearest double by the Polars engine, so\naddend=2**53 + 1 added 2**53, while the JAX engine refused the same line.\nThe refusal already applied to divisor, floor and cap now applies to\ninitial, multiplier and addend too. It runs at the call, before the plain\nrecurrence is chosen, so both the plain and the stepped call refuse.\n\ninitial does not split between the engines: both read the opening as its\ndouble and round it the same way. It is refused anyway, because the\nrounding is still silent and nobody wrote the number it is read as.\n\n2**53 and -2**53 are still answered, the same on both engines.\n\nFor #244\n\n* fix(projection): the whole-number refusal says to bring the value in as a float column\n\nA whole-number column past 2**53 is refused when the plan runs, so \"bring it in as a column\" pointed at another refusal. The message and the changelog line now say a float column.\n\nFor #244",
          "timestamp": "2026-12-08T20:38:12+13:00",
          "tree_id": "c40ff2fb3c7f96206232ca2207e742268292c30a",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/599c7de7889cc019e04157f5f39d63ecaecc8786"
        },
        "date": 1796715882827,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.394,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.306,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.149,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 53.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 224.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.984,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 8.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 199.5,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.6,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.358,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2793.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 267.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.625,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 615.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 266.5,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.54,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.306,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4336.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 656,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.05,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3278.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884.9,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.32,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.836,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4579.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4245.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 19.929,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5017.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8571.5,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.91,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "9aff65fc7add009170f9b79fccd55e42184f808f",
          "message": "fix(jax): a refusal names a caught per-period cell by its row, not \"policy\" (#248)\n\nThe at-completion report named a per-period cell \"policy N, period P\",\nwhere N was the zero-based row of the book the engine ran. On a book\nfiltered to drop its first policy that named \"policy 1\" for the policy\nwhose id is 3, and a reader who looked up policy_id 1 found nothing. A\nper-policy cell was already named \"row N\", so the engine worded one fact\ntwo ways.\n\nEvery caught cell now goes out as \"row N, period P\", including a state\ngraph's cells and a table read refused on the host, all of which share the\none place that words a position. The engine knows no policy id column, so\nthe row is what it can honestly name.\n\nFor #246",
          "timestamp": "2026-12-08T21:23:39+13:00",
          "tree_id": "53615b2419cca2e353fe4bac42d9017899aa7e6c",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/9aff65fc7add009170f9b79fccd55e42184f808f"
        },
        "date": 1796718643279,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.372,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.288,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.105,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 76.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 224.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.72,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 11.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 198.4,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.86,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.243,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 4115.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 266.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.215,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 823,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 265.3,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.498,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 6675.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 656.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.365,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 4228.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 883.6,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.58,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 15.138,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6605.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4215,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 17.865,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5597.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8570.4,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.18,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "1a39fff06d7cdd12f63e958568cb4c962f9368ef",
          "message": "fix(escape): a window written through polars_native, as 1.0.0 advised, warns for a release (#249)\n\n1.0.0 declared no window. Its own refusal told modellers to write\naf.x.polars_native().list.head(n), and its curves page taught\npolars_native().list.tail. Once list.slice was declared, with head and tail\nas its spellings, the escape refused those lines as a second record of a\ndeclared operation, so a model written to 1.0.0's advice stopped on 1.1.0.\n\nThe escape now lets list.head, list.tail and list.slice through, recorded as\nPolars text exactly as 1.0.0 recorded them, and warns once at the line: the\nsame advice as the refusal, and that the spelling is refused from the next\nrelease. The warning is a FutureWarning, which Python shows by default\nwherever the model runs; a DeprecationWarning is hidden outside __main__,\nand a model run by gspio is not __main__. Every other covered method is\nrefused as before.",
          "timestamp": "2026-12-08T21:46:27+13:00",
          "tree_id": "191e703907509b9ebfa203880d3a9ec518bdcb0f",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/1a39fff06d7cdd12f63e958568cb4c962f9368ef"
        },
        "date": 1796719937887,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.326,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.252,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.123,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 65,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 224.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.833,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 9.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 198.4,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.77,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.288,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3472.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 267.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.423,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 702.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 265.2,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.94,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.75,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5714.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 659.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.767,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3614,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 883.6,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.58,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 16.502,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6059.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4246.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 17.975,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5563.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8570.3,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.09,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "b2fea6c8098c10801effc5ca0ca46d013b8b6760",
          "message": "fix(polars): gaspatchio's own calls raise no Polars 1.42 deprecation (#251)\n\nPolars 1.42 warns wherever explode() is left to its empty_as_null default,\nwhich Polars 2.0 changes. run_aggregated and for_each_scenario with a\nper-period aggregator hit that from inside gaspatchio, so a model run with\nwarnings as errors stopped on it instead of returning its totals.\n\nEvery explode the package calls now passes empty_as_null=True, the value\nPolars substitutes today when it is left out, so no value changes now or\nwhen the default flips: the per-period aggregators and sketches, the\nscenario fold, the graph filter, the artifact's text-column check, the\nyearfrac docstring example, the gspio describe snippet and the level-4\ntutorial's reconciliation script.\n\nThe same search found two other 1.42 deprecations raised from package code.\nThe error panel's wide-table truncation concatenates with\nhow=\"horizontal_extend\", which Polars names as today's behaviour and which\nthese three equal-height frames give identically. The model-point reader\nno longer passes cache=True: scan_csv has ignored it since 1.39, and\nscan_parquet's default is already True.\n\nFor #250",
          "timestamp": "2026-12-09T10:31:25+13:00",
          "tree_id": "4360739aa5a003116bbc71159b01ec926574f683",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/b2fea6c8098c10801effc5ca0ca46d013b8b6760"
        },
        "date": 1796765851771,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.386,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.285,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.145,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 55.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 225.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.946,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 8.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 199.5,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.52,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.341,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2932.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 268.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.534,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 651.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 266.4,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.5,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.224,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4496.4,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 658.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.891,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3459,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884.7,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.3,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.304,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4694,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4249.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 18.757,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5331.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8571.5,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.88,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "f918ecd81db21dcc4bf95ac6d210757a1c578d1c",
          "message": "fix(multistate): the advice for probability moving between states names StateGraph (#253)\n\nThe refusal for a rollforward op that reads an expression over a running\nbalance said probability moving between states is one\nprojection.accumulate() per state, repeated in sweeps with recovery. That\npredates StateGraph. It now names StateGraph first (gaspatchio.multistate,\nworked through by gspio tutorial init disability-income) and keeps the\nper-state accumulate route only for porting a hand-built Kolmogorov sheet\ncell for cell, as the model-building skill already says. The sentence on a\nratchet reading the fund is unchanged.\n\ngspio grade's I2 finding, its module docstring and the comment on the\ncoupling check keep \"a chain of states that never reads back is one\naccumulate per state\", which an absorbing chain still is, and add that\nprobability moving between states with recovery or with rates keyed on the\nstate is a StateGraph.\n\nStateGraph.probability now says when a rate moves lives: the rate at\nperiod t moves the lives in src at boundary t to dst at boundary t + 1, and\nnothing moves at the last boundary. The fold does exactly that: a rate of\n0.5 at position 1 alone puts half the lives in dst from boundary 2.\n\nThe refusal's test now pins StateGraph ahead of the per-state route.\n\nFor #252",
          "timestamp": "2026-12-09T11:16:56+13:00",
          "tree_id": "790d16238be1705f3b25dae8a7ecb5a08ee93352",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/f918ecd81db21dcc4bf95ac6d210757a1c578d1c"
        },
        "date": 1796768528327,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.314,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.226,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.11,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 72.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 225.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.73,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 11,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 198.5,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.64,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.24,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 4166.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 267.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.215,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 823,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 265.4,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5.06,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.488,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 6720.4,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 659.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.28,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 4386,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 883.7,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.53,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 13.964,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 7161.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4195.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 15.832,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 6316.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8570.7,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.13,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "426fcd6d75f9410febbb757bfa2831418d4b8fed",
          "message": "docs(multistate): say what a while_in= payment is paid on, whatever its timing (#255)\n\n* docs(multistate): say what a while_in= payment is paid on, whatever its timing\n\nA while_in= payment is made on the lives in the state at the start of the\nperiod, those leaving during it included; timing= sets only when the cash\nfalls within the period, and so its discounting. A model paying only the\nlives still in the state at the period's end puts the period's survival in\npattern=. The docstring showed this only through the cashflow example's\nnumbers. collects() shares the rule and now says so.\n\nRefs #254\n\n* docs(multistate): the survival in pattern= is exp(-h * H) on intensity exits\n\nOne less the exit rates is the period's survival only for exits declared\nwith g.probability. For g.intensity exits the rates are annual forces and\nthe survival the fold uses is exp(-h * H); one less the force gives a\nwrong, even negative, pattern. A state's exits are all one kind.\n\nRefs #254",
          "timestamp": "2026-12-09T14:09:04+13:00",
          "tree_id": "c40b434f0a2e6ce74d157534d4fafad81ea96f51",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/426fcd6d75f9410febbb757bfa2831418d4b8fed"
        },
        "date": 1796778950733,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.375,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.278,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.141,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 56.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 226.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.939,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 8.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 198.9,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.66,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.347,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2881.8,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 268.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.513,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 660.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 265.8,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.36,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.213,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4518.8,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 657.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.95,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3389.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884.1,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.33,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.204,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4716.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4215.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 18.961,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5274,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8571.1,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.89,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "fa958a5e793c6f49975f6bc161ceea9532d7ca0a",
          "message": "fix(multistate): a reserve of every stream warns when a unit stream on a move is valued with others (#257)\n\n* fix(multistate): a reserve of every stream refuses a stream paid 1 on a move\n\nA stream paid a literal 1 on a move is how a model counts the lives\nmaking it, read back with g.cashflow. g.reserve and g.held_reserve with\nno payments= value every declared stream, so 1.0.0 valued such a count as\nmoney, silently. Both now refuse it, naming the stream and saying to list\nthe money streams in payments= or give the stream its amount. Naming the\nstreams is never refused; a unit stream while in a state, another amount,\nand a column of ones are not caught. Tests that valued a unit stream on a\nmove through the default now name it.\n\nRefs #256\n\n* fix(multistate): warn, never refuse, when a unit stream on a move is valued with others\n\nA stream paid 1 on a move may be a count of the lives making it or a unit\nbenefit; nothing at declaration says which. g.reserve and g.held_reserve\nwith no payments= now value it exactly as before, and warn, once at the\nmodeller's line, when it carries no pattern and is valued with at least\none other stream, naming the payments= lists that say which it is. A sole\nunit stream, an assurance factor, is valued as asked without a word. The\nten tests the refusal changed are back as they are on main.\n\nRefs #256",
          "timestamp": "2026-12-09T15:42:40+13:00",
          "tree_id": "e39e631d8ffb71725799403ad146223ef5bbfef0",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/fa958a5e793c6f49975f6bc161ceea9532d7ca0a"
        },
        "date": 1796784628771,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.508,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.374,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.184,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 43.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 226.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.288,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 200.1,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 7,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.447,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2237.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 268.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.089,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 478.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 267,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.67,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.922,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3422.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 658.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.825,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2614.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 885.3,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.31,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 27.998,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3571.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4176.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 24.361,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4104.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8572.1,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.87,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "21aad395833f35d0d1aeb1b32e08bc77e7c63358",
          "message": "fix(multistate): read a fold's fields out together, not one at a time (#259)\n\n* fix(multistate): read a fold's fields out together, not one at a time\n\nEach valuation's fold answers one struct field per state per stream: the\nlives, the cash, the value at the start and the reserve held in each\nstate. They were read out with one struct.field() each, which costs\nPolars time in the struct's width, so the read-out grew with the square\nof the field count. A 54-state long-term care model has 7,390 fields a\nvaluation, and spent 73 s of a 74 s in-memory collect there (122 s\nstreaming).\n\nThe fields are renamed to their hidden columns and unnested in one step.\nThe hidden names cannot meet a column of the model's, so a model column\nnamed like a field (occ_0, held_0_0) still folds. The same model now\ncollects in about 9 s in-memory and 12 s streaming, every value the same\nto the bit.\n\nThe test folds a product of 26 states and 48 streams, 1,370 fields, and\nholds each read to the same read of a product declaring that stream\nalone, on both engines.\n\nFor #258\n\n* fix(multistate): refuse a fold answer whose fields are not as laid out\n\nThe fields are renamed by position before they are unnested, and a rename\nby position does not raise when the struct holds a field more, a field\nfewer, or two in another order: it drops, ignores or swaps names. The read\nit replaced went by name and raised. So the struct's field names are now\nheld to the layout's, in order, before the rename, and anything else is an\ninternal invariant violation naming what is missing, unexpected and first\nout of place.\n\nTests hand the read-out a struct with a field missing, two swapped, a field\nmore, and a name short; each is refused.\n\nFor #258",
          "timestamp": "2026-12-10T07:22:51+13:00",
          "tree_id": "ab41eec4fbbf7b734f3e2ded80b006fcdde8cfd8",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/21aad395833f35d0d1aeb1b32e08bc77e7c63358"
        },
        "date": 1796840967094,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.397,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.319,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.152,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 52.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 224.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.002,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 199.1,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.59,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.358,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2793.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 266.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.65,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 606.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 266.1,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.61,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.239,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4466.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 656.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.155,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3169.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884.4,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.41,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.233,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4709.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4168.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 20.207,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4948.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8571.1,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.95,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "3885555ff7a1acf09571922b27a041ad34f25302",
          "message": "feat(multistate): declare a state's decrements applied in order (#261)\n\n* feat(multistate): declare a state's decrements applied in order\n\nA basis often gives a state's decrements in turn: death first, then lapse\namong the survivors, then inception among the survivors of both. Models\nwrote that composition into each rate by hand, (1 - q) * (1 - w) * i, and\na rate changed in one place had to be changed in every rate after it.\n\ng.probabilities_in_order(state, stages) takes the decrements as a list of\nstages, each a dict of moves to their rates, and declares each move as an\nordinary probability whose rate is the composition written out: a move in\nstage k takes its own rate times, for each earlier stage, one less that\nstage's rates summed. The product records the moves a modeller writes by\nhand, tree for tree and with the same fingerprint, so nothing in the\nformat, the kernel or the JAX engine changes, and a reviewer reads the\norder in the rates.\n\nThe call declares a state's exits whole: a state with an exit declared\nanother way, a second call for the state, and a later g.probability or\ng.intensity on it are refused, naming the fix. A state of forces is\nrefused, since forces compete rather than apply in turn.\n\n* fix(multistate): refuse a decrement order whole, in g.probability's words\n\nTwo ways the call failed badly, found in review. A rate g.probability\nrefuses by name -- a column given as its name, \"w\" -- reached the\ncomposition's arithmetic first and raised a bare TypeError. Each rate is now\nread as g.probability reads a rate before any move is composed, so it is\nrefused in the same words, from any stage.\n\nAnd a call refused part-way left the moves before the refusal on the graph,\nthe state unmarked, so the corrected call was refused as already declared.\nThe call is now all or nothing: a refused move takes back the ones before\nit.",
          "timestamp": "2026-12-10T09:36:07+13:00",
          "tree_id": "cfda67ca88d2214f871be4b014309a728b7e1305",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/3885555ff7a1acf09571922b27a041ad34f25302"
        },
        "date": 1796849065109,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.508,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.384,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.194,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 41.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 224.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.356,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 5.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 199.8,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.99,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.475,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2105.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 267.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.187,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 457.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 266.7,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.6,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.945,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3395.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 656.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 4.041,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2474.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 885.1,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.37,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 28.235,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3541.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4217.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 25.496,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 3922.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8572,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.9,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "06c1d1b0dbb9e2da37523a9f735c86655a6de20f",
          "message": "feat(multistate): pay only the lives that stay, and every move out of a state (#262)\n\n* feat(multistate): pay only the lives that stay, and every move out of a state\n\nA payment while in a state is made on the lives in it at the period's\nstart. A benefit paid monthly in arrears to those still on claim had to\nwrite the state's survival into its pattern by hand: one less the exit\nprobabilities, kept in step with the moves by the modeller, and with\nannual forces not writable at all without the period's length.\n\ng.pays(..., lives=\"staying\") pays only the lives still in the state at\nthe period's end. The product records the stay as a new leaf of the\npayment's pattern, stay, the pattern itself or its left factor, defined in\nsection 17: one less each move out of the state's per-period probability,\nsubtracted in the product's order of its moves, a force converted as the\nmoves convert it. The fold reads it off the forces it lays once, so it is\nthe stay the lives are moved on, bit for bit, and a changed rate moves the\npayment with the moves. JAX reads it off its converted rates the same way.\nA reader that predates the leaf refuses a file holding it by name, rather\nthan paying every life that started the period; no existing file or digest\nmoves.\n\non=(src, \"*\") pays every move out of a state, as (\"*\", dst) pays every\nmove into one. The grid shows each cell's stay for a staying stream.\ngspio audit validate refuses a stay anywhere but the factor of an\nend_of_period payment's pattern in its own state.\n\n* fix(multistate): a staying payment survives a later clock, and validate's stay rules\n\nThree findings from review. A clock declared after a lives=\"staying\"\npayment in its state checks the payment on the grid, and the check did not\nknow the stay, so the model was refused; clock first was accepted. The\ngrid check now passes the stay, a value of the cell.\n\ngspio audit validate accepted a stay in the pattern of a payment made\nwhile in a state no move leaves, which the builder refuses as it refuses\nany payment there. It is now refused by validate too.\n\nPast a pooled rung, whether the fold lays the exits out of a state was\nworked out for every payment; only a staying payment reads it, so models\nwithout the feature do not pay for it.",
          "timestamp": "2026-12-10T11:58:35+13:00",
          "tree_id": "53fe7cfdfbec4361ae071d3770340b2f1244515c",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/06c1d1b0dbb9e2da37523a9f735c86655a6de20f"
        },
        "date": 1796857491313,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.379,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.283,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.144,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 55.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 224.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.947,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 8.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 198.9,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.58,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.358,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2793.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 266.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.584,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 631.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 265.9,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.42,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.279,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4387.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 656.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.03,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3300.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884.1,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.33,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.754,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4596.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4232.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 19.051,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5249.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8570.9,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.88,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "13e3d7db54b9c06271b0c265b2d6d997aeb2a573",
          "message": "perf(frame): type a fold's reads once, and keep the filtered schema (#263)\n\n* perf(frame): type a fold's reads once, and keep the filtered schema\n\nDeclaring the 54-state model spent most of its time typing expressions\nthat read the fold's hidden struct columns: they missed the dtype cache\n(their roots were not in the frame's schema) and fell back to a probe\nover the whole plan. The roots are now typed from the schema or the\nregistered struct types, so those reads are cached and probed on a\nminimal frame. The frame's filtered schema is kept until the plan or\nits hidden set changes, rather than rebuilt on every read.\n\nDeclare on the 54-state book, 24 policies: 7.97 s to 7.13 s. Outputs\nare bit-identical; no API or audit-format change.\n\nFor #258.\n\nClaude-Session: https://claude.ai/code/session_01ANKD9D7WPsb1yLcevpHMwp\n\n* fix(frame): hand each schema read a copy of the kept schema\n\nThe kept schema was handed out itself, so a caller that changed what it\nread (s = af.schema; s[\"ghost\"] = pl.Float64()) changed every later read\nof the frame. Each read now gets a copy; the filtering stays kept.\n\nFor #258.\n\nClaude-Session: https://claude.ai/code/session_01ANKD9D7WPsb1yLcevpHMwp",
          "timestamp": "2026-12-10T14:37:35+13:00",
          "tree_id": "88b4e24bb4486c511323f5b52c334a3c47b89a42",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/13e3d7db54b9c06271b0c265b2d6d997aeb2a573"
        },
        "date": 1796866986014,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.314,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.229,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.103,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 77.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 227.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.679,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 11.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 196.2,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.59,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.225,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 4444.4,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 269.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.141,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 876.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 263,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5.07,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.38,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 7246.4,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 664.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.133,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 4688.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 881.3,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.55,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 13.208,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 7571.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4199.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 15.11,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 6618.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8568,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.14,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "72266fc8a3043c4dc80b2d53723df17aced98671",
          "message": "perf(multistate): evaluate an input once for the cohorts that cannot tell it apart (#264)\n\n* perf(multistate): evaluate an input once for the cohorts that cannot tell it apart\n\nA book of rating cells differs cell by cell only in what a few rates read\n(a load on the healthy lives' incidence, say). Every other fold input reads\nno column that varies between the cohorts of one term, so it is the same\nlist for each of them; the fold evaluated it again for every cohort. On the\n54-state model that was 2,302 of 2,347 inputs, about 7 s a further cell.\n\nWithin a term group, an input whose columns hold no value that varies\nbetween its cohorts -- a key varying where its sign of zero does, though\nthe input reads the key alone -- is evaluated once on the group's first\ncohort and laid beside every row, and a slice of such a group folds many\ncohorts at once. Where the evaluation refuses, the group folds as before,\nso a refusal is traced and said exactly as it was, of the same cohort.\n\nOutputs are bit-identical on in-memory and streaming.\n\nFor #258.\n\nClaude-Session: https://claude.ai/code/session_01ANKD9D7WPsb1yLcevpHMwp\n\n* test(multistate): nulls and NaN in a key decide sharing as they decide cohorts\n\nA key holding a null, a NaN and a number is three cohorts, and a rate that\nreads it folds each on its own rate whether its inputs are shared or not;\nan all-null or all-NaN key is one cohort and shares as one.\n\nFor #258.\n\nClaude-Session: https://claude.ai/code/session_01ANKD9D7WPsb1yLcevpHMwp\n\n* fix(multistate): bound a shared slice by its cells, and refold a refusal unshared\n\nReview on #264 found two things. The shared slice budget was taken for every\ngroup with a shared input, however small its share; it is now taken only when\nthe shared cells are at least half a row's cells, and sized by both budgets.\nA refusal raised while sharing could name a different cohort depending on\nwhere slices fell; the group is now refolded unshared at the default budget,\nso the refusal names the same cohort main names.\n\nSign columns now mark their key as varying, so +0.0 and -0.0 are not shared.\nTests cover a book with two terms and keys of four types, a refusal while\nsharing, and a rate reading last period that reads its own row alone.\n\nFor #258\n\nClaude-Session: https://claude.ai/code/session_01ANKD9D7WPsb1yLcevpHMwp",
          "timestamp": "2026-12-10T21:17:02+13:00",
          "tree_id": "a12fe22194ce27f086bee1bd1fb3cfbb6281da65",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/72266fc8a3043c4dc80b2d53723df17aced98671"
        },
        "date": 1796891609406,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.489,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.396,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.186,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 43,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 227,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.31,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 201.4,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 7.04,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.449,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2227.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 268.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.128,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 469.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 268.3,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.74,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.903,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3444.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 657.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.911,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2556.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 886.6,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.35,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 27.732,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3605.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4194.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 24.246,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4124.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8573.7,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.87,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "6f3e5caa90d49f8bb1e337b92b51af9a06fcecdd",
          "message": "fix(refusals): JAX names the policy as Polars does; three fold refusals say the fix (#265)\n\n* fix(refusals): JAX names the policy as Polars does; three fold refusals say the fix\n\nRuled for 1.1.0 (the refusal-wording tidy):\n\n- JAX names the first policy a refusal caught by the book's identifier and\n  its row, as Polars does: \"policy_id=P4 (row 3)\". The column is chosen by\n  one rule both engines and the runner read (gaspatchio/_policy_id.py):\n  --policy-id-column where told, else policy_id, policy_number, ... A book\n  with no such column is named by its rows as before. A refusal met while\n  settling a batch named the row within its batch; it now names the book's.\n- A rate outside [0, 1] and exits summing above 1 end their sentence and say\n  what to write: a probability is a share of the state's lives in the\n  period; exits applied in turn are declared with g.probabilities_in_order.\n- \"projects no periods\" for a zero term said nothing true: such a policy runs\n  for month 0 alone, and is now said so.\n\nMessage text only; no values, no format change.\n\nClaude-Session: https://claude.ai/code/session_01ANKD9D7WPsb1yLcevpHMwp\n\n* docs(changelog): the refusal-wording tidy\n\nClaude-Session: https://claude.ai/code/session_01ANKD9D7WPsb1yLcevpHMwp\n\n* fix(jax): an arriving lookup key past the interval names its policy\n\n`_outside_the_interval` sets the row it met the key at, but the read passed\nthe refusal through `_in_group`, which built a new DomainRefused without it,\nso the report still said a bare row. The group now keeps the row, and the\nrefusal names `policy_id=P4 (row 3)` as every other refused key does.\n\nFor #258\n\nClaude-Session: https://claude.ai/code/session_01ANKD9D7WPsb1yLcevpHMwp",
          "timestamp": "2026-12-10T22:00:38+13:00",
          "tree_id": "8dd39a7402a6ffef2b17d2e977e6dda805e1c0cd",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/6f3e5caa90d49f8bb1e337b92b51af9a06fcecdd"
        },
        "date": 1796893706128,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.493,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.366,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.187,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 42.8,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 226.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.252,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 199,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.7,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.463,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2159.8,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 267.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.045,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 489,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 266.1,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.42,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.888,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3462.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 657.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.954,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2529.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884.2,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.37,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 27.2,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3676.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4250.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 25.472,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 3925.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8571.2,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.94,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "b0d9f41e67c43e8c4757ff97af048ce0e7d44bdc",
          "message": "fix(graph): refuse a recorded filter that reads an assumption table when written (#266)\n\n* fix(graph): refuse a recorded filter that reads an assumption table when written\n\nA replay applies the recorded selection to the book before it projects,\nand the file carries a table only for the calculations that read it. A\nfilter on a looked-up rate (Table.lookup, MortalityTable.at) therefore\nexported, validated as executable, and stopped on its replay with a raw\nKeyError advising the replaying process to build the table, which a\nreplay of a file cannot do.\n\nselection_no_replay_can_make() now lists a step whose tree reads a\ntable, so the executable export refuses it by name, with the move.\nvalidate --deep holds an executable file's selection to the same check,\nso a file written before the export refused is refused in the same\nwords. The audit profile still carries the step. No format change.\n\nFixes #243.\n\nClaude-Session: https://claude.ai/code/session_01ANKD9D7WPsb1yLcevpHMwp\n\n* fix(graph): validation answers a malformed reads with findings, not a crash\n\nDeep validation asked the replay check of every executable document, and that\ncheck walks each step's reads; a `reads` that is a number raised TypeError\nfrom `validate_artifact(deep=True)`. The replay is now asked only of a document\nwhose steps and nodes hold their published shapes, and the schema layer\nreports the rest. The same document also crashed the ordinary semantic pass in\n`book_columns`, which iterated a node's `reads`; that walk now reads past a\nmalformed one. Three malformed documents are pinned.\n\nFor #243\n\nClaude-Session: https://claude.ai/code/session_01ANKD9D7WPsb1yLcevpHMwp",
          "timestamp": "2026-12-10T22:48:40+13:00",
          "tree_id": "193090a6e25451322fbb8caa21a23d2512950313",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/b0d9f41e67c43e8c4757ff97af048ce0e7d44bdc"
        },
        "date": 1796896429887,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.311,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.231,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.105,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 76.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 227.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.666,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 12,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 197.4,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.34,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.245,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 4081.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 269.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.173,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 852.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 264.2,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.79,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.461,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 6844.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 663.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.209,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 4526.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 882.4,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.51,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 13.842,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 7224.4,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4208.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 15.479,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 6460.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8569.4,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.12,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "3b15d60df8f91d09226b7c6665fa0d2a0f9f4945",
          "message": "perf(multistate): fold each valuation of a StateGraph once, however many follow it (#267)\n\nmaterialise reads a fold's staged plan twice -- for its cohorts and to join\nits answer back -- and the staged plan holds every fold laid before it.\nNothing held it once, so each earlier fold ran again for every later one:\nwith n valuations of one product the first folded 2**(n-2) times. Five\nreserves at five discounts ran 16 folds, ten ran 512, on either engine.\n\nThe staged plan is cached, so both reads take one evaluation. Every value\nis the same to the bit, and a refusal raised in a fold says the same words.\nA test counts the folds of five valuations and holds each to its value\nalone, on both engines.\n\nFor #258.\n\nClaude-Session: https://claude.ai/code/session_01ANKD9D7WPsb1yLcevpHMwp",
          "timestamp": "2026-12-11T07:10:51+13:00",
          "tree_id": "78ea3052bd816b21e6a62c2a6b8733ef92ee8bb7",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/3b15d60df8f91d09226b7c6665fa0d2a0f9f4945"
        },
        "date": 1796926705492,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.494,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.368,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.182,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 44,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 226.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.289,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 199,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 7.08,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.449,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2227.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 268.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.087,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 479.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 266.1,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.65,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.882,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3469.8,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 657.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.826,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2613.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884.1,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.33,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 27.939,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3579.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4199.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 23.596,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4238,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8571.2,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.84,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "a4a07026f6d51bcd1a615220fcf4602c5a984277",
          "message": "fix(conformance): the citation reader opens a cited document only beside its bundle (#268)\n\n* fix(conformance): the citation reader opens a cited document only beside its bundle\n\nA citation bundle names the document it cites, and the reader joined that\nname to the bundle's directory and opened whatever the result was. So the\ncontent of a bundle chose which file was read: a relative path left the\ndirectory and an absolute one ignored it. The published citations.json\nnames corpus.json, a file beside it, and that is the only meaning the\nfield was written to have.\n\nThe reader now holds `cites` to that meaning: the bare name of a file in\nthe bundle's own directory, read as a name on POSIX and on Windows alike.\nAnything else is refused with a message that names the value and the\nfix, before any other file is opened. It does not strip the path and\ncarry on: a bundle that names a path is saying something the reader does\nnot understand, and guessing which file it meant is the reader's error to\navoid.\n\nServes \"sharp knives, no magic\" (strict about the meaning inferred from\na field). Strains none: no published bundle changes its reading.\n\n* fix(conformance): hold the cited path to the bundle's directory a second way\n\nThe rule is unchanged: `cites` is the bare name of a file beside the\nbundle. After the name passes, the path it forms is now normalized and\nchecked to lie in the bundle's directory before it is opened, so the\nrule is stated on the path as well as on the name. Nothing the name test\naccepts is refused by the second test.\n\nA name holding a NUL joins the refused set. It passed the name test and\nfailed inside the read with a traceback; it cannot name a file, and it\nnow gets the message the other refusals get.\n\n* fix(conformance): take the bundle's directory as the system resolves it\n\nThe second check, added one commit back, formed the bundle's directory by\ncollapsing its path as text. A bundle reached through a directory link\nfollowed by `..` is in the directory the link points into, one level up;\ncollapsed as text, `link/..` is the link's own parent. The reader then\nopened a same-named file in that other directory. The first commit of\nthis change did not do that: it opened `bundle.parent / cites` and let\nthe system resolve it.\n\nThe directory is now the one the system resolves. The cited name is still\njoined as written, so a link beside the bundle is followed as before: it\nis the reader's own file system, not the bundle's content.\n\nTwo tests: a bundle reached through a link and `..`, with an edited\ncorpus of the same name waiting where the text reading would look; and a\ncorpus linked in beside the bundle.",
          "timestamp": "2026-12-11T10:00:20+13:00",
          "tree_id": "f6a14950698e1f93ba6ed3eaf5aa8b78c6ad8de6",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/a4a07026f6d51bcd1a615220fcf4602c5a984277"
        },
        "date": 1796936767733,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.339,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.258,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.131,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 61.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 229.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.847,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 9.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 200.6,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.47,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.287,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3484.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 269.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.439,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 694.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 267.5,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5.01,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.747,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5724.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 659,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.776,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3602.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 885.7,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.59,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 16.649,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6006.4,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4242,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 18.103,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5523.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8572.9,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.09,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "2c13f38fdd73ee3c1d13a9dac01a6e4b29cd0a03",
          "message": "chore(deps): bump the github-actions group across 1 directory with 11 updates (#270)\n\nBumps the github-actions group with 11 updates in the / directory:\n\n| Package | From | To |\n| --- | --- | --- |\n| [actions/setup-python](https://github.com/actions/setup-python) | `7.0.0` | `7.1.0` |\n| [astral-sh/setup-uv](https://github.com/astral-sh/setup-uv) | `7.6.0` | `10.4.2` |\n| [Swatinem/rust-cache](https://github.com/swatinem/rust-cache) | `2.9.1` | `2.9.3` |\n| [actions/upload-artifact](https://github.com/actions/upload-artifact) | `7.0.1` | `7.0.2` |\n| [actions/setup-node](https://github.com/actions/setup-node) | `7.0.0` | `7.2.0` |\n| [actions/download-artifact](https://github.com/actions/download-artifact) | `8.0.1` | `8.0.2` |\n| [anchore/sbom-action](https://github.com/anchore/sbom-action) | `0.24.0` | `0.24.4` |\n| [pypa/gh-action-pypi-publish](https://github.com/pypa/gh-action-pypi-publish) | `1.14.2` | `1.14.3` |\n| [benchmark-action/github-action-benchmark](https://github.com/benchmark-action/github-action-benchmark) | `1.22.1` | `1.22.2` |\n| [google/osv-scanner-action/.github/workflows/osv-scanner-reusable-pr.yml](https://github.com/google/osv-scanner-action) | `2.5.0` | `2.7.1` |\n| [google/osv-scanner-action/.github/workflows/osv-scanner-reusable.yml](https://github.com/google/osv-scanner-action) | `2.5.0` | `2.7.1` |\n\n\n\nUpdates `actions/setup-python` from 7.0.0 to 7.1.0\n- [Release notes](https://github.com/actions/setup-python/releases)\n- [Commits](https://github.com/actions/setup-python/compare/5fda3b95a4ea91299a34e894583c3862153e4b97...6d4fd22b20465ccc0f7354476588e8df7c9ca0e0)\n\nUpdates `astral-sh/setup-uv` from 7.6.0 to 10.4.2\n- [Release notes](https://github.com/astral-sh/setup-uv/releases)\n- [Commits](https://github.com/astral-sh/setup-uv/compare/37802adc94f370d6bfd71619e3f0bf239e1f3b78...36300bab3f61b84e19f32b6bd26b7897f3c7e951)\n\nUpdates `Swatinem/rust-cache` from 2.9.1 to 2.9.3\n- [Release notes](https://github.com/swatinem/rust-cache/releases)\n- [Changelog](https://github.com/Swatinem/rust-cache/blob/master/CHANGELOG.md)\n- [Commits](https://github.com/swatinem/rust-cache/compare/v2.9.1...d1527c8f67ef9af357290475d4af4b0fab8f12e0)\n\nUpdates `actions/upload-artifact` from 7.0.1 to 7.0.2\n- [Release notes](https://github.com/actions/upload-artifact/releases)\n- [Commits](https://github.com/actions/upload-artifact/compare/043fb46d1a93c77aae656e7c1c64a875d1fc6a0a...cf430e030ddbb5b0abf93d22962f4752f3646cd9)\n\nUpdates `actions/setup-node` from 7.0.0 to 7.2.0\n- [Release notes](https://github.com/actions/setup-node/releases)\n- [Commits](https://github.com/actions/setup-node/compare/820762786026740c76f36085b0efc47a31fe5020...8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce)\n\nUpdates `actions/download-artifact` from 8.0.1 to 8.0.2\n- [Release notes](https://github.com/actions/download-artifact/releases)\n- [Commits](https://github.com/actions/download-artifact/compare/3e5f45b2cfb9172054b4087a40e8e0b5a5461e7c...9000827ccba6bdab643e8b6fd33ac0654aef8333)\n\nUpdates `anchore/sbom-action` from 0.24.0 to 0.24.4\n- [Release notes](https://github.com/anchore/sbom-action/releases)\n- [Changelog](https://github.com/anchore/sbom-action/blob/main/RELEASE.md)\n- [Commits](https://github.com/anchore/sbom-action/compare/e22c389904149dbc22b58101806040fa8d37a610...dfcb83b97731532d72be422cbc51ee64adb6fd56)\n\nUpdates `pypa/gh-action-pypi-publish` from 1.14.2 to 1.14.3\n- [Release notes](https://github.com/pypa/gh-action-pypi-publish/releases)\n- [Commits](https://github.com/pypa/gh-action-pypi-publish/compare/dc37677b2e1c63e2034f94d8a5b11f265b73ba33...7245906fb61fa33a13554f9d5fb856fe61758086)\n\nUpdates `benchmark-action/github-action-benchmark` from 1.22.1 to 1.22.2\n- [Release notes](https://github.com/benchmark-action/github-action-benchmark/releases)\n- [Changelog](https://github.com/benchmark-action/github-action-benchmark/blob/master/CHANGELOG.md)\n- [Commits](https://github.com/benchmark-action/github-action-benchmark/compare/52576c92bccf6ac60c8223ec7eb2565637cae9ba...4322e5726e6334590d251fc4f92bec0efafc45dc)\n\nUpdates `google/osv-scanner-action/.github/workflows/osv-scanner-reusable-pr.yml` from 2.5.0 to 2.7.1\n- [Release notes](https://github.com/google/osv-scanner-action/releases)\n- [Commits](https://github.com/google/osv-scanner-action/compare/8deb546fdb875b9996d27d4950be7312dac076a1...32d3cd482bdadfb38b186c0ad1b031902d55d932)\n\nUpdates `google/osv-scanner-action/.github/workflows/osv-scanner-reusable.yml` from 2.5.0 to 2.7.1\n- [Release notes](https://github.com/google/osv-scanner-action/releases)\n- [Commits](https://github.com/google/osv-scanner-action/compare/8deb546fdb875b9996d27d4950be7312dac076a1...32d3cd482bdadfb38b186c0ad1b031902d55d932)\n\n---\nupdated-dependencies:\n- dependency-name: actions/download-artifact\n  dependency-version: 8.0.2\n  dependency-type: direct:production\n  update-type: version-update:semver-patch\n  dependency-group: github-actions\n- dependency-name: actions/setup-node\n  dependency-version: 7.2.0\n  dependency-type: direct:production\n  update-type: version-update:semver-minor\n  dependency-group: github-actions\n- dependency-name: actions/setup-python\n  dependency-version: 7.1.0\n  dependency-type: direct:production\n  update-type: version-update:semver-minor\n  dependency-group: github-actions\n- dependency-name: actions/upload-artifact\n  dependency-version: 7.0.2\n  dependency-type: direct:production\n  update-type: version-update:semver-patch\n  dependency-group: github-actions\n- dependency-name: anchore/sbom-action\n  dependency-version: 0.24.4\n  dependency-type: direct:production\n  update-type: version-update:semver-patch\n  dependency-group: github-actions\n- dependency-name: astral-sh/setup-uv\n  dependency-version: 10.4.1\n  dependency-type: direct:production\n  update-type: version-update:semver-major\n  dependency-group: github-actions\n- dependency-name: benchmark-action/github-action-benchmark\n  dependency-version: 1.22.2\n  dependency-type: direct:production\n  update-type: version-update:semver-patch\n  dependency-group: github-actions\n- dependency-name: google/osv-scanner-action/.github/workflows/osv-scanner-reusable-pr.yml\n  dependency-version: 2.7.1\n  dependency-type: direct:production\n  update-type: version-update:semver-minor\n  dependency-group: github-actions\n- dependency-name: google/osv-scanner-action/.github/workflows/osv-scanner-reusable.yml\n  dependency-version: 2.7.1\n  dependency-type: direct:production\n  update-type: version-update:semver-minor\n  dependency-group: github-actions\n- dependency-name: pypa/gh-action-pypi-publish\n  dependency-version: 1.14.3\n  dependency-type: direct:production\n  update-type: version-update:semver-patch\n  dependency-group: github-actions\n- dependency-name: Swatinem/rust-cache\n  dependency-version: 2.9.3\n  dependency-type: direct:production\n  update-type: version-update:semver-patch\n  dependency-group: github-actions\n...\n\nSigned-off-by: dependabot[bot] <support@github.com>\nCo-authored-by: dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>",
          "timestamp": "2026-12-11T10:12:44+13:00",
          "tree_id": "64e80f1ab0e22373256f68d43d5ec07112dc17cc",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/2c13f38fdd73ee3c1d13a9dac01a6e4b29cd0a03"
        },
        "date": 1796937567558,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.384,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.29,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.146,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 54.8,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 224,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.958,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 8.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 198.5,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.56,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.346,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2890.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 266.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.556,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 642.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 265.2,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.5,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.219,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4506.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 658.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.008,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3324.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 883.6,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.36,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.076,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4744.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4160.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 19.297,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5182.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8570.3,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.92,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "c33f285c4e517c04e96ac65b9b5c9a2ea41039c1",
          "message": "chore(deps): thiserror 2.0 and approx 0.7 in core (#271)\n\nTwo of the four requirement bumps in #172, with the lock resolved.\n\nthiserror moves to the 2.0 line; the lock already carried 2.0.12 for\nother crates, so no crate is added and the notices do not change.\napprox, a dev-dependency, moves to 0.7.0.\n\nLeft where they are, on purpose:\n\n- sha2 stays on 0.10.9. It is pinned to the version the lock already\n  carries for polars-plan, as the comment beside it says; 0.11.3 would\n  add a second sha2 and five crates under it to every wheel.\n- criterion stays on 0.5. With 0.8.2 the pull-request benchmark\n  comparison read one case, array_lookup_1k, at 1.6x to 2.4x its\n  published point on three runs out of three, with no change to the code\n  under measurement, and its neighbours level. Moving the harness moves\n  the published series, so it is a change of its own, with the series\n  re-based on purpose.",
          "timestamp": "2026-12-11T10:26:30+13:00",
          "tree_id": "9991051b5cca3e0675beb1658ff66d09b4ad748b",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/c33f285c4e517c04e96ac65b9b5c9a2ea41039c1"
        },
        "date": 1796938489424,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.499,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.386,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.195,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 41,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 227.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.356,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 5.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 201.4,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.95,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.454,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2202.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 268.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.147,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 465.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 268.4,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.73,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.947,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3393.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 653.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 4.007,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2495.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 886.6,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.36,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 27.798,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3597.4,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4233.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 24.796,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4032.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8573.4,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.89,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "43985e739ed43715b267a8d956f52a4e2d5f1558",
          "message": "perf(multistate): fold each valuation in one branch of the plan, so declaring stays linear (#269)\n\n* perf(multistate): fold each valuation in one branch of the plan, so declaring stays linear\n\nEach valuation of a StateGraph read its cohorts off the frame's plan and\njoined its answer back onto that same plan: two readings of one plan. #267\nheld the plan once at run time, but every reader that walks the plan -- the\nschema each assigned line types it with, among them -- still walked both\nreadings, and each fold doubled what the next one walked. Declaring 16\nvaluations of one product took 0.21 s and each two more about three times\nas long.\n\nThe fold is now one expression over the plan. It reads the columns its\ncohorts are told apart on as one struct, folds each cohort once, and\nanswers the cohorts' answers packed one list per type, beside each row's\ncohort. Each field is then read out of its pack and gathered onto the rows\nin an expression of its own, so the optimiser still keeps only the fields\nsome line reads, and drops a valuation no line reads. Packed, because a\nstruct of a 54-state product's 7,390 fields costs Polars time in its width\nto read each field from, every time it types the plan.\n\nTwo things follow from the fold running inside an expression:\n\n- The in-memory engine raises a refusal from an expression again with the\n  expression written beneath it, by the fold's working columns. The fold\n  remembers what it raised, and the frame's collect, the batch runners and\n  the grid door cut the engine's addition back to the fold's own words,\n  under every error mode, as the streaming engine already raises them.\n- The batch guard reads the plan as Polars writes it. The fold is a module\n  class, so the plan pickles without cloudpickle, and the guard knows the\n  fold and each gathered field by their shape and the valuation they name,\n  where it knew the old map step by its cohorts.\n\nEvery value is the same to the bit, and every refusal's words are the same.\n\nFor #258.\n\nClaude-Session: https://claude.ai/code/session_01ANKD9D7WPsb1yLcevpHMwp\n\n* docs(changelog): the single-branch fold; drop the sign dtype the join schema needed\n\nThe fold no longer states a schema for a cohorts step, so the helper that\ntyped each float key's sign for it has no caller.\n\nFor #258.\n\nClaude-Session: https://claude.ai/code/session_01ANKD9D7WPsb1yLcevpHMwp\n\n* docs(changelog): say which refusals the single-branch fold changes\n\nThe entry said every refusal's words are the same, and two change where a\nvaluation is not read. A refusal inside a valuation no selected line reads\nis no longer raised, since that valuation is not folded. And a JAX collect\nno longer runs the Polars fold first, so it refuses in JAX's words, as an\nEngineRefusal: a horizon a line sets null is refused at that engine_native\nline, before any book is read. This corrects the fold commit's message too.\n\nFor #258.\n\nClaude-Session: https://claude.ai/code/session_01ANKD9D7WPsb1yLcevpHMwp\n\n* docs(changelog): say the single-branch fold costs memory in memory and time declaring\n\nStreaming peaks fall, but on the in-memory engine the 54-state model peaks\n0.4 to 3.1 GB higher, since each valuation's whole answer is held beside the\nplan while its read fields are gathered, and declaring it takes about 1.5 s\nlonger. The entry said neither.\n\nFor #258.\n\nClaude-Session: https://claude.ai/code/session_01ANKD9D7WPsb1yLcevpHMwp",
          "timestamp": "2026-12-11T10:47:08+13:00",
          "tree_id": "f3db9478449ea53cc9048547d0ab272dd355489c",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/43985e739ed43715b267a8d956f52a4e2d5f1558"
        },
        "date": 1796939824880,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.473,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.353,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.191,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 41.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 228.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.245,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 204.5,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.52,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.447,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2237.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 269.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.092,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 478,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 271.6,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.68,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.753,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3632.4,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 661.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 4.307,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2321.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 889.6,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.56,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 25.995,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3846.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4237.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 25.97,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 3850.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8576.5,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "957a0311c2f6dd3ba68f855cad792b495b4ed2ac",
          "message": "fix(graph): name the table's own keys, and a move that works, for a filter on a table rate (#274)\n\n* fix(graph): name the table's own keys, and a move that works, for a filter on a table rate\n\nThe export's refusal of a filter on a table rate always suggested\naf.filter(af.age >= 41), whatever the table was looked up by, naming a column\nthe model may not have. It now names the columns that table's read takes --\naf.age for a table keyed on age, af.band for one keyed on band -- and no\nexample threshold.\n\nThe JAX engine, replaying a file written before that refusal, said to export\nthe file again, which the export now refuses. For a selection no replay can\napply it says to choose the rows before the model runs instead. The refusals\nthemselves, and when they are raised, are unchanged, as is the phrase\n\"chooses rows on a rate read from the assumption table\".\n\nFor #243.\n\nClaude-Session: https://claude.ai/code/session_01ANKD9D7WPsb1yLcevpHMwp\n\n* fix(graph): name a table read's keys in brackets, and only when each is a column as written\n\nTwo points from review of the refusal's move:\n\n- A key column the frame keeps a name for -- an accessor such as `date`,\n  a method, an underscore name -- was advised as `af.date`, which reads the\n  accessor, not the column. Which names those are is the frame's to say,\n  and the graph package does not import the frame, so the move names every\n  key in brackets, which always read the column: `af[\"age\"]`.\n- A calculated key -- `af.issue_age + 1` -- was named by the column inside\n  it, hiding the calculation. The move names keys only when every key is a\n  plain column or a value written in place; otherwise the sentence keeps\n  its form without the dashed clause.\n\nThe phrase the corpus matches on is unchanged.\n\nFor #243.\n\nClaude-Session: https://claude.ai/code/session_01ANKD9D7WPsb1yLcevpHMwp",
          "timestamp": "2026-12-11T15:54:48+13:00",
          "tree_id": "0346ddfa4d70f43c1c9f72c9dde6ef1ef47ae55a",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/957a0311c2f6dd3ba68f855cad792b495b4ed2ac"
        },
        "date": 1796958163082,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.482,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.377,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.185,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 43.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 223.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.284,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 198.9,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.94,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.445,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2247.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 265.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.114,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 473,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 265.6,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.75,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.899,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3449.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 658,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.826,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2613.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 883.8,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.32,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 27.686,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3611.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4198.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 24.063,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4155.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8570.8,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.87,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "65bc4fe715a704e99c418d62d5dda196b79dc15a",
          "message": "chore(ci): name the setup-uv version the twine-check step runs (#276)\n\nThe release job's setup-uv step pins 36300bab (v10.4.2) but its trailing\ncomment still said v7: the #270 bump rewrote the pin and left the comment,\nbecause the comment carried a note after the version. The release SBOM now\nrecords each action by that comment, so it listed setup-uv v7 where v10.4.2\nruns. The note moves to its own line, so the trailing comment is the bare\nversion, as on every other pinned step, and the next bump rewrites it.\n\nNo pin changes.\n\nClaude-Session: https://claude.ai/code/session_01ANKD9D7WPsb1yLcevpHMwp",
          "timestamp": "2026-12-11T18:13:43+13:00",
          "tree_id": "90301b354475427f584d08261e77afcf6b886c07",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/65bc4fe715a704e99c418d62d5dda196b79dc15a"
        },
        "date": 1796966416064,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.431,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.304,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.156,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 51.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 227.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.991,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 8.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 198.1,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.35,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.376,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2659.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 268.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.75,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 571.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 265.3,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.65,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.346,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4262.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 659.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.443,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2904.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 883.7,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.47,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.572,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4635.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4195.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 20.891,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4786.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8570.2,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.97,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "26827927be72f8b5263771be92a0080425a98f1a",
          "message": "feat(assumptions): read a rate between a table's pivots with Table.lookup(interpolate=) (#278)\n\n* feat(assumptions): spell an interpolated lookup and record it as lookup.interpolated\n\nTable.lookup(..., interpolate=\"age\", extrapolate=None|\"flat\"|\"linear\") reads\na rate between a table's pivots on one numeric key, the other keys exact\n(GSP-294, ruled 2026-12-10). This commit spells the read and records it; the\nPolars rule comes next.\n\nThe read is its own identifier, never extra attributes on lookup: a reader\nthat predates it then refuses the file by name instead of reading the table\nexactly. The operands and the four lookup attributes are lookup_node's own;\ninterpolate records the processed key column, extrapolate what the read does\npast its pivots. An exact read is recorded exactly as before.\n\nEach misuse is refused at the line the model wrote, naming the fix: a key\nthat is not a dimension, a text key, one pivot, extrapolate= without\ninterpolate=, an extrapolate= other than flat or linear, more than one key,\nand pivots that differ between combinations of the other keys (naming them).\n\n* feat(assumptions): Polars reads lookup.interpolated, and the format says what it means\n\nAn interpolated read is two exact reads of the existing kernel, at the pivot\nbelow the key and the pivot above it, joined by the straight line between\nthem. Everything that picks the pivots and the weight depends on the key\nalone, so it runs per element (per policy, or per period of a list key)\nbefore either read. No Rust change.\n\n- A key on a pivot carries weight zero and reads that pivot's stored value\n  exactly, the last pivot included.\n- Past the ends: extrapolate=None hands the kernel the key as written, so it\n  misses under the read's own on_missing; \"flat\" holds the end pivot;\n  \"linear\" carries the end segment on.\n- Under on_missing=\"raise\" a missed row is read once more at the key as\n  written, so the refusal names 32.5, not the pivot 30.\n- A NaN key, and an infinite key under \"linear\", are refused when the frame\n  collects, naming the key column and the count.\n\nThe record lands in the same commit because the lowering and the vocabulary\nare held equal by the census: clause 11.1.44, the identifier and signature\nschedule rows, the attribute keys, the trace sentence, the fingerprint and\nedge tables, the reference reader, eleven published vectors\n(interpolated.json, zero tolerance, worked from the clause), the boundary\nreview note and the rebuilt kit. The read is not a one-value row yet:\nwhether section 17's cells carry it is decided next, with the state graph.\n\nThe table's name moves the fingerprint, as it does on an exact lookup.\n\n* feat(jax): the JAX engine answers lookup.interpolated\n\nTwo reads of the basis through _selected, at the pivot below the key and\nthe pivot above it, joined by the straight line between them (11.1.44). The\npivots come off the payload once, and a basis whose pivots differ between\ncombinations of the other keys is refused by name, as on Polars.\n\n- The product is rounded before the sum: left to itself XLA fuses the two\n  into one multiply-add and lands one unit in the last place away from\n  Polars and the reference reader. With the barrier every published case\n  agrees exactly (agreement ratio 0.0 on locked JAX).\n- A miss under raise is read once more at the key as written, so the\n  refusal names 32.5. An infinite key past the ends is a miss, stated here\n  because the basis refuses a key that is not finite as out of range.\n- A NaN key, and an infinite key under extrapolate=\"linear\", are refused\n  under two new declared checks: before anything is compiled where the key\n  came with the book, at completion where a calculation made it.\n\nAll eleven published cases land: nine value passes and both refusals\nmatched. coverage.json, agreement.json and expectations.json are\nregenerated from the run, and the kit's index carries the new row.\n\n* feat(assumptions): an interpolated lookup in state graph rates and under scenario shocks\n\nA state graph's rate may read between pivots on the periods in a state:\na recovery rate published at 0, 6, 12 and 24 months on claim, read on the\nmonths-in-state grid, equals bit for bit the same rate read exactly off a\ntable spelling out every month's interpolated value, on Polars and on JAX.\n\nThe read is one value per cell (each answer depends on its own key and the\ntable alone), so it now carries section 11.1's one-value mark: section 17's\ncells admit it, the reference reader folds it, and the identifier table\nsays yes. The cell path's lookup rewriting and the state graph's\ntable-naming refusals treat lookup and lookup.interpolated alike, through\none named set.\n\nUnder a ScenarioRun shock the read lowers against the table shocked for\neach scenario, as an exact read does: a +10% shock moves the line between\npivots by 10%. A flag key on the exact dimension of an interpolated read is\nread as its 0 or 1, as on lookup.\n\n* docs: lookup interpolates when asked\n\nThe modeller-facing places that said a lookup is exact-match only now say\nit is exact unless interpolate= names one numeric key: AGENTS.md (and the\nCopilot instructions generated from it, within the byte budget a Codex\nsession merges), the model-building skill's common mistake 20, which now\nshows the read between breakpoints in place of a full-range table, the\nspreadsheet-conversion row for an approximate VLOOKUP, and the Table\nconstructor's on_missing note. The tutorials' own exact reads stay as they\nare, because they are exact.\n\nThe 1.1.0 changelog states the spelling, the edge rule, the refusals, where\nthe read works, and why it is a new identifier: a 1.0.0 reader refuses a\nfile holding lookup.interpolated rather than reading the table exactly.\n\n* perf(assumptions): an interpolated read per period refers to each read fewer times\n\nPolars does not share a repeated plugin call inside one expression, so every\nplace the Polars rule referred to a read, or to the pivots it is keyed at,\nran it again. At 10,000 policies by 360 periods the read took about 1.4 s\nagainst 11 ms for an exact read of the same table.\n\n- The segment is one search_sorted of the pivots inside list.eval, a short\n  chain over the key alone that runs over the flat values; the cut and the\n  nested when chains it replaces kept list.eval off that path.\n- A key on the last pivot takes that pivot at both ends, so its weight is\n  0/0, read as zero, and it reads the stored value without a separate\n  select between two answers.\n- The NaN guard is added to the answer as a zero rather than wrapped round\n  the key, so a Python check no longer sits inside every reference to it.\n- Under on_missing=\"raise\" the probe that names a miss as written keys off\n  the sum of the two reads, not the whole answer.\n\nEvery published case still agrees at zero tolerance. Per period on the\nstreaming engine: about 300 ms under nan and 500 ms under raise, down from\n1.0-1.4 s; an exact read is 11 ms. A kernel that interpolates is what would\nclose the rest, and is outside this change.\n\n* fix(assumptions): an interpolated read answers the end value under flat, and a miss as the exact read does\n\nReview of #278 at ff4cc519.\n\n- Under extrapolate=\"flat\" a key past the last pivot drew the line at weight\n  one, v_lo + 1.0 * (v_hi - v_lo), which is not always the stored end value:\n  rates 0.001 to 0.01 answered 0.010000000000000002 on Polars and 0.01 on\n  JAX. The key is now held to the pivots before the segment is chosen, so it\n  reads the end pivot exactly.\n- A null key under on_missing=\"nan\" or a fill answered null; the exact read\n  answers the miss value. The weight is now zero for a null key, so the read\n  falls through to the miss.\n- A key on a pivot now takes that pivot at both ends, so a blank answer cell\n  beside it no longer blanks its stored value (Polars, JAX and the reader).\n- Both reads are made silently and the read's own policy is applied to the\n  answer, so a fill is the whole answer and never one end of a line; Polars\n  drew a line to the fill where JAX and the reader returned it.\n- The probe that names a miss under raise hands the key over as written,\n  never converted to the table's key type, and follows the shape of the\n  whole read, so a key per policy beside a key per period runs.\n- A per-period interpolated key written as a bare Polars expression, with no\n  frame to say its shape, is refused by name instead of failing inside Polars.\n- The reference reader masks lookup.interpolated's table digest in a state\n  graph's identity, as the producer does; a missing extrapolate attribute is\n  refused by the reader and JAX as on Polars; the reader no longer applies\n  the exact read's 2**53 key range to the interpolated key.\n- Clause 11.1.44 states the rule the engines use (a key on a pivot reads it,\n  flat holds the key first), and the changelog, the clause and a docstring\n  say how 1.0.0 refuses the file: through the formulas fingerprint, with its\n  plain validation passing.\n\nThree new published vectors pin the flat end with the 0.001 to 0.01 pair and\nthe two blank-cell cases; every case agrees at zero tolerance on Polars, JAX\nand the reference reader. Tests now assert the miss value exactly and compare\nlines exactly.",
          "timestamp": "2026-12-12T13:55:07+13:00",
          "tree_id": "f5f8960190761b6157178bdb0c6c49c9e555b612",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/26827927be72f8b5263771be92a0080425a98f1a"
        },
        "date": 1797037359339,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.477,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.36,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.181,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 44.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 228.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.278,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 198.2,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 7.06,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.445,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2247.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 270.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.072,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 482.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 265.1,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.66,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.909,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3437.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 661.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.798,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2633,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 883.4,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.31,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 27.963,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3576.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4234.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 23.61,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4235.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8570.2,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.84,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "259a4e4dac16f84aa1c263d20491ebc4517e065e",
          "message": "fix(multistate, graph): start refusals say which policies they refuse; a category from the book names the cast that clears it (#280)\n\n* fix(multistate): say which policies a start refusal is about, as every fold refusal does\n\nA state graph valued from each policy's own start refuses a policy whose\nstart the line does not list, a policy with no start, and a policy starting\nin a clocked state with no time_in= or entry value. On Polars those three\ngave the count and the fix, and nothing a reader could filter the frame on,\nwhere every other fold refusal ends with the policies it refuses as the\nframe holds them.\n\nEach now ends the same way, by the values a filter is written with: the\nstart column as the model passed it, and a seed as the valuation was passed\nit -- \"The policies it refuses include every one holding af.status='exited';\nfilter the frame on those values to find them.\" Several unlisted starts are\njoined with \"or\". The first sentence of each refusal is unchanged, as the\nstage 4 spec words it; JAX's refusals, which name the first policy by id and\nrow, are unchanged.\n\n* fix(graph): a category the book arrives with is refused with a cast in the book, not to_text()\n\nThe calculation graph has no name for a Categorical or an Enum, and the\nrefusal's move was \".to_text() carries every value unchanged\". That is right\nfor a column the model calculated: written under the same name, the\nconverted column is the one the frame holds. It is wrong for a column the\nbook arrives with -- af.status_text = af.status.to_text() writes a text\ncolumn beside it, and the Enum still arrives, so the export (and a run on\nJAX, which goes through it) is refused again with the same advice.\n\nA category on an input node now names the cast that clears it, in the book\nbefore it becomes the frame -- book.with_columns(pl.col('status').cast(\npl.Utf8)), or the list cast for a list of categories -- and says why\n.to_text() in the model does not. A calculated category, and a column\nwritten into the plan, keep .to_text() as their move.\n\n* fix(graph): a category nested past the list depth keeps the depth refusal's move\n\nA list of categories nested deeper than the format names is refused on its\ndepth, whatever its elements are, so a cast of its elements to text would be\nrefused again. The cast in the book is now offered only where the category is\nwhat refused the column; past the depth the refusal keeps its own move.",
          "timestamp": "2026-12-12T19:37:21+13:00",
          "tree_id": "e42d3685b631be240d758f2c088a2c1a08644e14",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/259a4e4dac16f84aa1c263d20491ebc4517e065e"
        },
        "date": 1797057726606,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.298,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.218,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.096,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 83.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 229.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.66,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 12.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 198.8,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.88,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.219,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 4566.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 272,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.083,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 923.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 265.7,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.95,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.364,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 7331.4,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 665.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.061,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 4852,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884.3,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.51,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 13.164,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 7596.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4257.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 14.456,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 6917.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8571,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.1,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "259a4e4dac16f84aa1c263d20491ebc4517e065e",
          "message": "fix(multistate, graph): start refusals say which policies they refuse; a category from the book names the cast that clears it (#280)\n\n* fix(multistate): say which policies a start refusal is about, as every fold refusal does\n\nA state graph valued from each policy's own start refuses a policy whose\nstart the line does not list, a policy with no start, and a policy starting\nin a clocked state with no time_in= or entry value. On Polars those three\ngave the count and the fix, and nothing a reader could filter the frame on,\nwhere every other fold refusal ends with the policies it refuses as the\nframe holds them.\n\nEach now ends the same way, by the values a filter is written with: the\nstart column as the model passed it, and a seed as the valuation was passed\nit -- \"The policies it refuses include every one holding af.status='exited';\nfilter the frame on those values to find them.\" Several unlisted starts are\njoined with \"or\". The first sentence of each refusal is unchanged, as the\nstage 4 spec words it; JAX's refusals, which name the first policy by id and\nrow, are unchanged.\n\n* fix(graph): a category the book arrives with is refused with a cast in the book, not to_text()\n\nThe calculation graph has no name for a Categorical or an Enum, and the\nrefusal's move was \".to_text() carries every value unchanged\". That is right\nfor a column the model calculated: written under the same name, the\nconverted column is the one the frame holds. It is wrong for a column the\nbook arrives with -- af.status_text = af.status.to_text() writes a text\ncolumn beside it, and the Enum still arrives, so the export (and a run on\nJAX, which goes through it) is refused again with the same advice.\n\nA category on an input node now names the cast that clears it, in the book\nbefore it becomes the frame -- book.with_columns(pl.col('status').cast(\npl.Utf8)), or the list cast for a list of categories -- and says why\n.to_text() in the model does not. A calculated category, and a column\nwritten into the plan, keep .to_text() as their move.\n\n* fix(graph): a category nested past the list depth keeps the depth refusal's move\n\nA list of categories nested deeper than the format names is refused on its\ndepth, whatever its elements are, so a cast of its elements to text would be\nrefused again. The cast in the book is now offered only where the category is\nwhat refused the column; past the depth the refusal keeps its own move.",
          "timestamp": "2026-12-12T06:37:21Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/259a4e4dac16f84aa1c263d20491ebc4517e065e"
        },
        "date": 1797272028685,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.335,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.258,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.12,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 66.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 227.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.85,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 9.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 201.8,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 7.08,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.278,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3597.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 269.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.422,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 703.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 268.8,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5.12,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.74,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5747.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 659.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.74,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3649.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 887.1,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.57,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 16.472,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6070.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4209.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 17.749,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5634.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8573.9,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.08,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "a86441ce364c06d39025d90a56cc32d1a9d73e56",
          "message": "perf(assumptions): read an interpolated lookup in the Rust kernel (#281)\n\n* perf(assumptions): read an interpolated lookup in the Rust kernel\n\nOn Polars an interpolated read was a Polars expression: the pivots, the\nweight and the line built from list.eval, two plugin reads and a probe.\nPolars does not share a repeated plugin call inside one expression, so\nevery reference the line made to a read ran it again, and a per-period read\nat 10,000 policies by 360 periods took 0.7-0.95 s against 11 ms exact.\n\nIt is now one plugin call, lookup_interpolated_by_table_and_hash, beside\nthe exact read's. core/src/assumptions/interpolate.rs computes each key's\ntwo pivots and weight and draws the line; the plugin reads the table at\nboth ends through the existing lookup_series and applies the read's own\nmiss policy to the answer, naming a miss by the keys as written under\nraise. A list key's ends are rebuilt on its own offsets, so a streamed\nslice keeps its own periods. Rust does not fuse the multiply and the add,\nso the answer is the clause's own order of operations, bit for bit.\n\nNothing recorded moves: the operation, its attributes, clause 11.1.44, the\nfourteen vectors, the JAX lowering and the reference reader are as they\nwere. A bare Polars key, which the expression form had to refuse for want\nof a frame to say its shape, is now read: the kernel sees the shape.\n\n* fix(assumptions): the kernel refuses a text or flag key, and checks its pivots\n\nReview of #281 at afe979a8.\n\n- On the bare-expression path, which the kernel now reads, a text or\n  Boolean key was cast to f64 and read as a number (\"32.5\" as 32.5). The\n  kernel now refuses a key, or a list key's inner type, that is not numeric,\n  naming the move: read it exactly, or convert it with .to_float().\n- The pivots are checked finite and ascending before the clamp and the\n  search use them, so a NaN pivot is refused in words instead of panicking.\n- The two refusals cite §11.1.44 again, as the Python check did.\n- The Rust line test pins the answer's bit pattern for a case a fused\n  multiply-add would round differently (0x3f8a1cac083126ea, not ...e9).\n- New tests: a bare text or flag key, per policy and per period, is\n  refused; a key past the top of whole-number pivots (45.5 on 30 to 45) is a\n  miss, NaN under nan and named under raise; a miss on a per-period key names\n  the list as written; and the streaming test now runs over real slices\n  (concatenated without a rechunk), with keys past the top pivot and null\n  lists.\n- The changelog says the kernel reads a bare key and refuses a text one.\n\n* fix(assumptions): the kernel reads a decimal key by its value, as the frame does\n\nA bare Decimal key, scalar or a list's inner type, was refused as not a\nnumber, while on a frame's column a decimal key is read as the f64 it is.\nThe kernel now accepts a decimal and reads it by its value; text and flags\nare still refused.",
          "timestamp": "2026-12-15T18:43:18+13:00",
          "tree_id": "439f4f04b81d0eca49c705aadc64b472b4ceeb1d",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/a86441ce364c06d39025d90a56cc32d1a9d73e56"
        },
        "date": 1797313862953,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.469,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.344,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.166,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 48.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 226.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.136,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 199.5,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.84,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.377,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2652.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 267.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.902,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 525.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 266.5,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5.05,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.388,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4187.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 656.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.709,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2696.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884.8,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.55,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 22.186,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4507.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4276.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 23.838,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4195,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8571.8,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.07,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "f62406a764e9b1eb6149d0cb8505f8daeff03747",
          "message": "feat(multistate): pay a StateGraph stream mid-period (#285)\n\n* feat(multistate): pay a StateGraph stream mid-period\n\nA disability or long-term care reserve valued by the trapezium rule pays\nthe mean of the lives in a state at a period's start and at its end,\nhalf a period's discount on. The nearest a StateGraph could come was\ntwo streams, half at the start and half at the end to the lives that\nstay, which pays the right lives and discounts each half from its own\nend of the period: by (1 + v) / 2 rather than sqrt(v).\n\ng.pays(..., while_in=..., timing=\"mid_period\") pays that mean and\ndiscounts it by sqrt(v(t)), on the Rust kernel, the JAX engine and the\nreference reader alike, on a clock and on the seed lane. The term is\nadded only for a mid-period stream, so every other value keeps its\nbits. A transition payment and lives=\"staying\" refuse it by name, and\ngspio audit validate refuses either written in by hand; it now also\nrefuses a transition payment recorded at any timing but end_of_period,\nwhich section 17 already required. prospective_value is unchanged.\n\nThe spec gains the value under v0-preview.3 with four conformance\nvectors. A 1.0.0 validator refuses a file carrying one at the\npayment's timing, plain and --deep, and reads every other file as\nbefore.\n\nPart of #284\n\n* docs(spec): say a state graph reads a rate wherever a declared move can take a life\n\nSection 17.1 said a rate is read only at the periods a life is in its\nstate, which could be taken to mean the periods a life reaches at the\nrates as valued, so that a rate of zero on a move would spare the\ntable behind the next state. Reach is structural: the reader and every\nengine decide which periods a state can hold a life from the declared\nmoves alone and never from a rate's value, so a table must cover every\nperiod a declared move can bring a life to. Say so.\n\nPart of #284\n\n* test(jax): record the four mid-period vectors as values the engine passes\n\nThe kit gains four state graph cases for a mid-period payment, so the\npublished count moves from 1016 to 1020, and each lands on value-pass\nthrough this engine; expectations.json says so case by case.\n\nPart of #284\n\n* docs(skills): state the two-stream gap as the bounds it lies between\n\nThe note said half at the start and half at the end to the stayers\nvalues a few parts per million high. That holds only when nearly every\nlife stays: the ratio runs from (1 + v) / (2 sqrt(v)) when all stay to\n1 / sqrt(v) when none do, about 0.2% at 5% a year monthly, and widens\nwith the share that leaves. Give the bounds instead.\n\nPart of #284",
          "timestamp": "2026-12-17T07:55:02+13:00",
          "tree_id": "5fe7c4777481407a4a670579cb522ebecd53d4a4",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/f62406a764e9b1eb6149d0cb8505f8daeff03747"
        },
        "date": 1797447666140,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.38,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.277,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.139,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 57.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 226.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.934,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 8.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 201,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.72,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.338,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2958.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 268.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.52,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 657.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 267.9,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.5,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.195,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4555.8,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 661.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.894,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3455.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 886.2,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.32,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 21.035,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4754,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4214,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 18.974,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5270.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8572.9,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.9,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "7cf135d55d6014c394b8efb8dc5e4f8b327b51ff",
          "message": "chore(deps-dev): bump vite to 8.3.7 in /viewer (#286)\n\nvite reaches the viewer only through vitest, the test runner; the viewer\npage is built with esbuild, so no shipped file changes. The lockfile alone\nmoves: vite 8.3.3 to 8.3.7, with the rolldown and postcss versions it\nrequires. package.json is unchanged.",
          "timestamp": "2026-12-17T17:26:09+13:00",
          "tree_id": "f0bd306a71ee0b558a22373b91fca6cb2a9b8aa7",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/7cf135d55d6014c394b8efb8dc5e4f8b327b51ff"
        },
        "date": 1797482041987,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.487,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.367,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.192,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 41.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 225.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.304,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 197.5,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.79,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.45,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2222.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 267.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.123,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 471,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 264.4,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.72,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.924,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3420,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 655,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.824,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2615.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 882.6,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.31,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 28.039,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3566.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4172.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 24.316,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4112.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8569.6,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.87,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "204321ff602b0941c4bf936dc42b3c4433222649",
          "message": "test(scenarios): give the freed-spike peak floor room to read short (#288)\n\nThe peak is measured over the baseline, and pages resident before the\nspike can be reused by it, so a 200 MiB spike measured whole read 49 KB\nunder the 195 MiB floor once in CI. 180 MiB still tells a spike measured\nwhole from one the sampler missed, which reads near 0.\n\nPart of #287",
          "timestamp": "2026-12-17T18:47:22+13:00",
          "tree_id": "d29c95e631c308e364d338b4b5ee40216963b28a",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/204321ff602b0941c4bf936dc42b3c4433222649"
        },
        "date": 1797486812556,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.38,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.277,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.139,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 57.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 226.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.936,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 8.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 200.8,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.73,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.34,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2941.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 268.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.526,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 655.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 267.6,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.49,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.206,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4533.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 658.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.891,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3459,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 885.9,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.31,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 20.995,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4763,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4303.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 18.702,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5347,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8572.7,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.89,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "8b560b61ad85233f4d1f91c2e1b160a590550de1",
          "message": "docs(skills): the 1.1.0 skill set, plugin 1.7.0 (#290)\n\n* docs(skills): a window of each policy's periods is the declared list.slice\n\n1.1.0 declares list.slice, with head and tail as its spellings, so a\ncolumn derived from an axis is cut with .list.head(n_periods), which\nrecords the operation every engine runs. The model-phases advice still\ntaught .polars_native().list.head(n_periods), which 1.1.0 runs with a\nwarning that it is refused from the next release. The same file's escape\nrow cited .list.head() as undeclared; it now cites .dt.year(), which is.\n\nconditionals-and-lists gains a short passage on head, tail and slice,\nheld to what their docstrings state, for a sheet that reads a stretch of\neach policy's timeline.\n\n* docs(skills): from_per_policy_grid's boundaries are unadjusted\n\nThe grid refuses a business-day calendar or a rolling convention rather\nthan accept one it would not apply. The skill now says so beside the\nexample, and points at from_calendar_grid for rolled dates on one grid\nshared by every policy.\n\n* docs(skills): accumulate carries a floor, a cap and the sheet's own order\n\n1.1.0's accumulate takes floor= and cap=, bounding each period's state\nafter its steps, and order= with divisor=, applying a sheet row's steps in\nthe sheet's own order. The skills still said accumulate cannot carry a\nfloor and taught a doubling scan for a floor that varies, and said a row\nin another order has to be refactored into one multiplier and one addend.\nPattern 7 is now accumulate(floor=..., reverse=True), which matches a\nplain loop bit for bit with a constant floor or one that varies by policy\nor period; no case the scan covered is left out. The recursive-patterns\ntable, its fit list and the discovery skill's conversion table say the\nsame. The tolerance advice for a refactored row stays.\n\nThe sweep loops write per-period columns over on every pass, and 1.1.0\nwarns once a frame holds ten earlier versions of them. The unstable-step\nsweep now calls materialize() every 8 sweeps and the recovery sweep every\n2, which releases the versions and gives the same values, and the skill\nsays why and names retain_superseded=False.\n\nThe claims test for Pattern 7 now holds the new fence to a plain loop, bit\nfor bit, in place of the scan it tested.\n\n* docs(skills): a multi-state workbook points at StateGraph\n\nThe off-calendar passage in model-phases named multi-state occupancy as\none accumulate per state. A multi-state product is a StateGraph; the\nlinked Pattern 6 already says so and keeps accumulate only for porting a\nhand-built Kolmogorov sheet cell for cell.\n\n* docs(skills): a total over a stretch of months sits beside the sums\n\nA modeller totalling the first year looks under sums, not under windows.\nThe aggregation block now says a total over a stretch of each policy's\nmonths (the first year, the last 12 months, the months still to come) is\na window then a sum, with four run examples and what a short policy gives.\n\n* chore(skills): plugin 1.7.0 for gaspatchio 1.1.0\n\nThe skill set changed for 1.1.0 (list.slice windows, accumulate floor/cap\nand order, unadjusted per-policy grid boundaries, StateGraph for\nmulti-state workbooks, totals over a stretch of months), and installs tell\nbundles apart by version, so the plugin moves from 1.6.0 to 1.7.0.\nManifests regenerated with scripts/gen_skill_manifests.py.\n\n* docs(skills): a floored rollback is a bounded accumulate everywhere it is named\n\nThe row-offset instructions in spreadsheet-conversion.md and the extending\nskill's performance ladder still sent a floored rollback to the reversed\nrollforward builder or a doubling scan, which Pattern 7 no longer carries;\nthe table above them already says accumulate(..., floor=, reverse=True).\n\nPart of #289",
          "timestamp": "2026-12-19T00:07:45+13:00",
          "tree_id": "7bf39c510cf2da6b07a116b7ad5e645cdeb2cd18",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/8b560b61ad85233f4d1f91c2e1b160a590550de1"
        },
        "date": 1797592533155,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.498,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.376,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.179,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 44.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 226.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.297,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 199.1,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 7.25,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.445,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2247.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 268.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.099,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 476.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 266.2,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.72,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.91,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3436.4,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 657.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.81,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2624.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884.4,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.31,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 28.098,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3559,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4181.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 24.177,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4136.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8571.4,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.86,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "2da1dc3263dd709192984926f7eb62c0755ae2dc",
          "message": "docs(changelog): file the 1.1.0 entries under a dated 1.1.0 heading (#292)\n\n1.1.0 was published from 204321ff on 2026-12-18 with its entries still\nunder [Unreleased]. An empty [Unreleased] stays above for what comes next.\n\nPart of #291",
          "timestamp": "2026-12-19T06:57:43+13:00",
          "tree_id": "62698b98fa5894950be93767fa8303b496d0267c",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/2da1dc3263dd709192984926f7eb62c0755ae2dc"
        },
        "date": 1797617005471,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.354,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.26,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.114,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 70.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 228,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.782,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 10.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 198.5,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.86,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.255,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3921.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 268.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.343,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 744.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 265.4,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5.27,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.533,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 6523.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 659.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.578,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3879,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 883.6,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.68,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 14.347,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6970.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4224.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 16.908,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5914.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8570.2,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.18,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "bc80babd7835ca252f48f4d7191df445478e6c3f",
          "message": "ci(benchmarks): start each Criterion run without local baselines (#301)\n\nSince 2026-12-10 the Criterion jobs in evals.yml have stored nothing: each\nbenchmark printed \"Failed to access file .../base/sample.json\" instead of\nits result. The last stored commit is the one that moved\nSwatinem/rust-cache to 2.9.3, whose cleanup now prunes old files in the\ncached target/ by age (upstream 258712b0), which can leave a baseline\ndirectory without its sample file. The comparison reads gh-pages, so the\nlocal baselines are deleted before the run.\n\nPart of #294.",
          "timestamp": "2026-12-20T17:32:21+13:00",
          "tree_id": "7a6ecdb70fe8e86c902d73bee6328b8b44fb211f",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/bc80babd7835ca252f48f4d7191df445478e6c3f"
        },
        "date": 1797741578848,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.303,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.22,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.098,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 81.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 230.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.669,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 12,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 200.2,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.83,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.221,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 4524.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 272.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.084,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 922.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 267.1,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.9,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.411,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 7087.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 664.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.103,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 4755.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 885.3,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.49,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 13.486,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 7415.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4214,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 14.451,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 6919.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8572.3,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.07,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "bc80babd7835ca252f48f4d7191df445478e6c3f",
          "message": "ci(benchmarks): start each Criterion run without local baselines (#301)\n\nSince 2026-12-10 the Criterion jobs in evals.yml have stored nothing: each\nbenchmark printed \"Failed to access file .../base/sample.json\" instead of\nits result. The last stored commit is the one that moved\nSwatinem/rust-cache to 2.9.3, whose cleanup now prunes old files in the\ncached target/ by age (upstream 258712b0), which can leave a baseline\ndirectory without its sample file. The comparison reads gh-pages, so the\nlocal baselines are deleted before the run.\n\nPart of #294.",
          "timestamp": "2026-12-20T04:32:21Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/bc80babd7835ca252f48f4d7191df445478e6c3f"
        },
        "date": 1797847036990,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.323,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.233,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.102,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 78.4,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 227.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.687,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 11.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 199.9,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.74,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.222,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 4504.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 269,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.111,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 900.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 267,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.362,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 7342.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 661.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.137,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 4679.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 885.3,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.57,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 13.308,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 7514.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4240.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 15.096,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 6624.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8572.2,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.13,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "606ff2f4576ee1f3822ce8c6263436b9f29f0e28",
          "message": "fix(tutorials): right totals in levels 1 and 2, and init copies the whole level (#306)\n\n* fix(tutorials): tutorial init copies the whole level\n\nA learner who ran tutorial init got the base model alone: no guide, no steps\nand, at levels 1 to 3, no model-points file to hand to gspio run or audit\nexport. The copy now holds the level's guide and steps beside its base model,\neach level goes to a folder of its own by default, and levels 1 to 3 ship the\npoints their models list in code.\n\n* fix(tutorials): levels 1 and 2 total twelve months, not thirteen\n\nA projection of twelve months has thirteen boundaries, and the models put a\npremium, a claim and an expense on every one, so their totals held one month\ntoo many. The closing boundary now carries no cashflow.\n\nLevel 1 step 03 also counted the first month's deaths twice: it filled the\nprevious period with 1.0 in front of a cohort that already starts at 1.0. It\nnow fills with 0.0, and claims fall at the end of the month.\n\nThe total the models called pv_net_cf was never discounted; it is now\ntotal_net_cf. Each model is held to a plain month-by-month loop in\ntests/test_tutorial_cashflows.py.\n\n* docs(changelog): number the tutorial entries\n\n* fix(tutorials): the level 3 reconcile hint names the points file it read\n\n* fix(tutorials): quote the points path in the level 3 reconcile hint",
          "timestamp": "2026-12-23T10:53:42+13:00",
          "tree_id": "3b688230eaf06d0e3c9ea0b79f830160ea62815a",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/606ff2f4576ee1f3822ce8c6263436b9f29f0e28"
        },
        "date": 1797976769514,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.331,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.26,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.123,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 65,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 226.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.837,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 9.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 202.4,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.8,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.28,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3571.4,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 268.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.418,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 705.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 269.2,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5.06,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.753,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5704.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 658.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.721,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3675.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 887.4,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.55,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 16.516,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6054.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4204.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 17.536,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5702.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8574.4,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.06,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "89a4f964f4dc5ba392cf6e0e9625303234d02075",
          "message": "fix(cli): tutorial init refuses a destination inside the tutorial it copies (#308)\n\n* fix(cli): tutorial init refuses a destination inside the tutorial it copies\n\nThe copy met the directory it was writing and copied that too, nesting\nuntil it raised RecursionError and leaving the partial copies behind.\nCopying the whole level (#306) widened this from base/ and the pattern\ncollections to every directory of a level.\n\n* docs(changelog): name the pull request",
          "timestamp": "2026-12-23T12:18:21+13:00",
          "tree_id": "e9bb8b82201eb276875d50691f0643576a80c703",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/89a4f964f4dc5ba392cf6e0e9625303234d02075"
        },
        "date": 1797981984755,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.516,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.381,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.19,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 42.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 222.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.278,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 201.5,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.73,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.448,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2232.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 264.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.071,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 482.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 268.5,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.62,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.848,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3511.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 655.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 4.017,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2489.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 886.6,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.41,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 27.381,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3652.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4214.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 26.498,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 3773.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8573.5,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.97,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "ae3c79c1e14addefae2966fe5bc4c6fd1ffae6c5",
          "message": "test(jax): hold the last exact comparisons to the band on the newest JAX (#309)\n\nJAX 0.12.2 moves some powers and factors in the last place, so ten tests\nthat compared to the bit fail on the row that installs the newest JAX.\nThey now use the 1e-12 band the other tests already use on that row.\nThe locked row still compares exactly.",
          "timestamp": "2026-12-23T13:13:05+13:00",
          "tree_id": "f07ba8e853cd3d4610ffd4630bf556a5f049641f",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/ae3c79c1e14addefae2966fe5bc4c6fd1ffae6c5"
        },
        "date": 1797985248813,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.497,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.378,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.185,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 43.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 221.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.307,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 197.8,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 7.06,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.454,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2202.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 263.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.17,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 460.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 264.6,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.78,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.915,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3430.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 650.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.871,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2583.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 882.8,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.33,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 27.924,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3581.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4193.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 24.579,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4068.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8569.7,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.88,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "511015f4b9ec85b0fdaf6ace5ef9952ed78950c9",
          "message": "docs(changelog): date the 1.1.1 release heading (#310)\n\ngaspatchio 1.1.1 was published from 99272edd (tag v1.1.1) on 2026-12-23. Its entries move from Unreleased to a dated heading.",
          "timestamp": "2026-12-24T13:49:20+13:00",
          "tree_id": "f4fd9fbf8f8e58c9688c079653813f2235745e50",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/511015f4b9ec85b0fdaf6ace5ef9952ed78950c9"
        },
        "date": 1798073847132,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.478,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.357,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.179,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 44.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 223.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.272,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 199.2,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 7.11,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.44,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2272.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 265.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.068,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 483.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 266.1,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.7,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.9,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3448.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 654.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.756,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2662.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 884.5,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.3,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 28.012,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3569.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4165.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 23.558,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4244.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8571.5,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.84,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "0c8915ccecc1ca0bcaf018273fdb3b949ccc11e9",
          "message": "feat(core)!: run on Polars 2.2 (#311)\n\n* feat(core)!: run on Polars 2.2\n\nMove the Python and Rust sides to Polars 2.2.0 together, and keep what 1.1\npromised: the same refusals, the same row order, and totals that give the same\nbits on every run at one batch size.\n\n* fix(diff-results): name unmatched policies in the order the files hold them\n\nPolars does not promise the order an anti join returns, so ask for it.\n\n* fix(frame): keep 0.0 and -0.0 apart when one frame holds both\n\nPolars 2.2.0 merges repeated calculations and reads an untyped 0.0 and\n-0.0 as the same argument of a compiled function. A frame holding both\nx / 0.0 and x / -0.0 silently gave both columns the first one's answer.\nOver x = [1.5, -1.5]:\n\n    x / 0.0     [inf, -inf]\n    x / -0.0    [inf, -inf] before, [-inf, inf] after and on 1.1\n\nFloor division, clip and the otherwise() of a list column did the same.\nA negative zero is now written as a typed literal, which Polars keeps\napart. Every other column is unchanged.\n\n* test: hold the order of unmatched policies and the one door for grouped sums\n\nThe names audit diff gives for policies only one file holds are the first\nin that file. A grouped sum over amounts goes through reduce_by_keys, which\ngives the same bits on every run; a new direct one now fails a test.\n\n* docs: say what moving to Polars 2.2 changes for a 1.1 model\n\nThe JAX README's Polars version follows the pin; its suite passes there.\n\n* ci: pin the clippy and notices jobs to Rust 1.95.0\n\nPolars 2.2 does not build on 1.94.0. The clippy count is 36 on 1.95.0,\nthe same as its ceiling, so CLIPPY_MAX does not move, and the notices\ncheck passes. The rust-tests job stays on stable.\n\n* fix(frame): a total skips the columns it can only answer null for\n\nTotalling one column at a time collected every column first, so a date that\ndoes not parse stopped sum(), product(), std() and var() of the others, and\nproduct() lost its numbers-first column order. Collect only the columns the\ntotal reads, and answer in the order the whole plan gives.\n\nThe column proxy stub imported polars.type_aliases, which Polars 2 removed;\nit now imports the same name from polars._typing. The changelog says what\nmax() and min() answer for a per-period column on Polars 2.\n\n* chore(ci): re-key two known duplicates the Polars 2 port reworded\n\nThe clone check identifies a duplicate by its text. The port changed\n`.into_iter()` to `.iter()` inside two pairs that are already on main, one in\nkey_encoder.rs and one in table.rs's tests, so both read as new. Swap their\ntwo fingerprints. The scan finds 26 duplicates here and 26 on main.\n\n* fix(frame): a total reads a column headed \"*\" by its name\n\nA total picks out the columns it reads, and Polars takes a bare \"*\" or\n\"^p.*$\" as a pattern rather than a name. A book with a text column under such\na header failed with a duplicate-column error where 1.1 totalled the others.\nSelect by literal name. A numeric column so named is still refused by Polars\nitself, as it was in 1.1.\n\n* docs(changelog): say what Polars 2 does to audit files and fingerprints\n\nAudit files from 1.0 and 1.1 read, validate and verify unchanged. A re-run's results file has other Parquet bytes, so its recorded fingerprint no longer matches; the note says so and names the command that compares values.\n\n* docs(changelog): state the slower rows as the final benchmark measured them\n\n* chore(release): set gaspatchio 1.2.0 and gaspatchio-jax 0.3.0\n\nVersion strings and the metadata generated from them. The two uv locks and Cargo.lock move only in these packages' own versions.",
          "timestamp": "2026-12-26T09:28:44+13:00",
          "tree_id": "dd571b2673e2fd66c4b91621904b4f4132a14b10",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/0c8915ccecc1ca0bcaf018273fdb3b949ccc11e9"
        },
        "date": 1798230910184,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.379,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.28,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.142,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 56.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 226.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.946,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 8.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 201.8,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.66,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.339,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2949.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 269.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.547,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 646.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 268.6,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.56,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.122,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4712.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 664.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.943,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3397.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 887.1,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.39,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 20.288,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4929,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4268.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 19.185,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5212.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8573.8,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.95,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "5258029ebdbffee3eb441371548f86213194d03f",
          "message": "feat(authoring)!: refuse a window written through the Polars escape (#312)\n\n1.1 declared list.slice, with head and tail as its spellings, and let\naf.x.polars_native().list.head(n) run for one more release with a warning\nthat the next would refuse it. This is that release.\n\nThe escape recorded the same number as Polars text, so two spellings of one\ncalculation had two fingerprints and only one could run on another engine.\nThe refusal names the direct spelling, which gives the same values. Audit\nfiles that already hold the old spelling still read.\n\nHeads the changelog section 1.2.0.",
          "timestamp": "2026-12-26T11:28:13+13:00",
          "tree_id": "14d03523e19c7e4b1e1d41a0dede32e04d002493",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/5258029ebdbffee3eb441371548f86213194d03f"
        },
        "date": 1798238162336,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.476,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.362,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.183,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 43.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 226.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.292,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 203.6,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 7.06,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.435,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2298.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 268.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.066,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 484,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 270.6,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.75,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.792,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3581.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 654.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.803,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2629.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 888.8,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.36,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 26.822,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3728.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4239.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 23.456,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4263.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8575.8,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.87,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "8e9fcd9e9abf70c4a951d70b28ec7a5f4252a2c8",
          "message": "fix(lowering): report a missing table key whose value no row uses (#313)\n\n* fix(lowering): report a missing table key whose value no row uses\n\nPolars 2 skips a `when` branch that no row in a chunk selects. A lookup held\nonly in such a branch never ran, so a key missing from its table was never\nreported: 1.1 stopped the run and 1.2.0 finished it.\n\nThe affected lowerings now calculate their operands before choosing between\nthem, wherever an operand can refuse. They are the power with a per-period\nexponent, present_value, the discount factor, previous_period and at_period\nwith a looked-up fill, fill_nan, list.slice, and a condition beside a null\nrun. A line without a lookup lowers as it did. Values and audit records are\nunchanged.\n\nServes \"Sharp knives, no magic\": a model with a gap in its table refuses to\nrun.\n\n* docs(changelog): number the missing-key entry\n\n* fix(lowering): report a missing key beside is_in, a written fill and a NaN test\n\nThree more lines chose between two answers before calculating them, so a key\nmissing from a table went unreported where no row used the rate:\n\n- `is_in` where every value is NaN\n- a per-period `fill_nan` with a rate looked up at a written key\n- a lookup's test joined by `&` or `|` to a comparison with NaN\n\nEach now calculates its operands first where one of them can refuse. The\ntests also check the values of a book whose policies choose differently.\n\nServes \"Sharp knives, no magic\": a model with a gap in its table refuses to run.\n\n* style(lowering): sort an import block\n\n* fix(audit): a chained when on a looked-up rate reads as the when written\n\nThe case is calculated before its null-run guard, so the guard reads both as\nheld fields. The reader compared the fields rather than what they hold, did\nnot know the guard, and the walk-through lost its first when. Also say in the\nchangelog which model can now stop.\n\n* test(audit): hold the whole text of a chained when on a looked-up rate",
          "timestamp": "2026-12-28T06:12:36+13:00",
          "tree_id": "7eb8734c960429f6e8cf33ed281321477681987a",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/8e9fcd9e9abf70c4a951d70b28ec7a5f4252a2c8"
        },
        "date": 1798392031864,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.475,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.366,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.189,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 42.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 227.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.298,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 205.1,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.87,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.439,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2277.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 270.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.094,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 477.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 272,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.77,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.761,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3621.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 660.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.82,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2617.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 890.2,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.38,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 26.877,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3720.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4284.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 23.912,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4182,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8577.2,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.89,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "eefe29816a9538d6d46429be4fe50815a6c11d75",
          "message": "fix(assumptions): name the value a per-period key missed (#314)\n\n* fix(assumptions): name the value a per-period key missed\n\nA missing key that varies by period was shown as the policy's run of values\ncut short, `(attained_age=[45, 45, … 50])`, which could leave out the one the\ntable lacks. The message now gives the key in the period that missed,\n`(attained_age=48)`, and the same for a rate inside a StateGraph, whose\nrefusal no longer has to call the keys a sample.\n\nA key two lookups share arrives under a name Polars made up. It is named by\nthe table's own key column.\n\nServes \"LLM-shaped from the inside out\": the message says the next move.\n\n* docs(changelog): number the missing-value entry\n\n* style(tests): format the fold refusal test\n\n* fix(assumptions): compare missed keys before writing them out\n\nA book that lacks one age misses it once for every policy and period that\nreaches it, and each miss was formatted before it was found to be a repeat.\nThe values are now compared first, so refusing costs about what it did.\n\nDrops the special case for a key two lookups share: such a key already\narrives under the name it had, and the engine's own name was never shown for\nit. Adds tests for a null and a NaN key, and records the StateGraph wording.\n\nServes \"LLM-shaped from the inside out\": the message says the next move.",
          "timestamp": "2026-12-28T06:57:59+13:00",
          "tree_id": "e7e823462d00dfdf17b2930e288b16f570fc531c",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/eefe29816a9538d6d46429be4fe50815a6c11d75"
        },
        "date": 1798394750876,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.477,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.362,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.191,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 41.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 226.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.283,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 204.6,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.72,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.442,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2262.4,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 269.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.13,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 469.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 271.6,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.82,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.812,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3556.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 659.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.838,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2605.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 889.9,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.36,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 26.849,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3724.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4284.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 24.163,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4138.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8576.9,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.9,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "4499809916500a3dffa6dfa1a6879975e3242d2c",
          "message": "fix(scenarios): refuse a frame's own total where the book is cut (#315)\n\n* fix(scenarios): refuse a frame's own total where the book is cut\n\nA model that read af.max() in a batch got the batch's figure, so its total could change with the batch size and nothing said so.\n\n* test(scenarios): a shocked term cannot lengthen another scenario's projection\n\n* docs(changelog): number the entry\n\n* fix(frame): refuse a total of a frame rebuilt from crossed values\n\nA frame a model rebuilt from collected values, in a scenario run with\nseveral scenarios in a batch, had no record of the scenario axis, so its\ntotal was answered over every scenario's rows. It is now marked where it\nis built.\n\nThe message leads with the per-policy horizon in a scenario run, because a\nfigure taken before the run does not follow a shocked column.\n\nrun_to_parquet no longer judges the policies it runs to measure memory,\nwhich are never written, so its automatic size answers a book that fits in\none batch.\n\n* fix(frame): let a side table's total stand in a batched run\n\nA table built before the run holds no batch's rows, so its total is the\nsame in every batch. It was refused wherever the book was cut; only a\nscenario run let it through. The frame is now marked by where it was built\nin both, and a side table the model joins the run's rows into is marked too,\nso its total is still refused.\n\n* fix(frame): stop marking a side table that a model joins\n\nA join changes the frame in place, so the mark outlived the run: a table\nbuilt before it was refused in later runs that joined nothing, and a join\nto another outside table was refused though neither held the run's rows.\n\nA table built before the run is no longer judged. Values a model takes out\nof its frame and puts into such a table are not seen, as they were not in\n1.2.0; the guide and the changelog say so, and tests pin the limit.\n\n* docs(guide): say which routes out of the frame are not seen\n\naf.materialize() hands back the same frame, which is still refused, so it\nis no longer listed. A frame built on a thread is not seen either, and a\ntable crossed before the run is refused in a scenario run; the guide now\nsays both. Tests pin the profile, thread and assignment routes.\n\n* fix(scenarios): answer a frame total where a batch holds one scenario\n\nOne scenario's batch is that scenario's whole book, so a total of the frame\nis the right figure there and is no longer refused. Scenarios sharing a\nbatch are refused as before, and so is a book already crossed with\nscenarios of its own, whose rows are still several scenarios'.\n\nThe plan now marks the frame it hands the model, in place of reading the\nscenario axis off the record, so a side table crossed before the run keeps\nits totals too.\n\n* fix(scenarios): refuse a frame total in a plan run on part of a book\n\nA plan at one scenario per batch cleared the mark a batch runner had set,\nso a model that runs a plan on its own batch answered from that batch and\nits totals moved with the outer batch size. The plan now records whether it\nwas handed one whole book. Where it was not, a batch or a book already\ncrossed with scenarios, the total is refused at any batch size, for the\nframe handed over and for one the model rebuilds, and the message no longer\noffers batch_size=1 as the way out.\n\nThe guide and changelog say that an automatic batch size also depends on\nthe number of scenarios, and that gspio audit export refuses such a plan.\n\n* fix(scenarios): judge a rebuilt frame in a plan run on part of a book\n\nA frame the model rebuilds from collected values was not judged at one\nscenario per batch, whatever the plan was handed. A plan run on one batch\nof a book, or on a book already crossed with scenarios, therefore answered\nfrom those rows when the model worked a column out in Polars, and the total\nmoved with the outer batch size. It is now judged there at every batch size.\n\nBoth refusals say that the plan was not handed one whole book and name the\nway out that works: hand it one, with an outer batch size that holds the\nbook or the book before the crossing.\n\n* docs(skills): say where a frame quantile is refused, and what to use there\n\nThe extending skill sent VaR to af.quantile, which a batched run now refuses\nand which is a percentile across policies, not scenarios. It now names the\nQuantile aggregator for a run and keeps af.quantile for a finished frame.",
          "timestamp": "2026-12-28T07:38:46+13:00",
          "tree_id": "2eeb4954341d968423a67e5b121b28d2a5838206",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/4499809916500a3dffa6dfa1a6879975e3242d2c"
        },
        "date": 1798397112380,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.382,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.282,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.148,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 54.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 228.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.935,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 8.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 204.1,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.32,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.343,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2915.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 269.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.545,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 647.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 271.1,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.5,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.131,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4692.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 664.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.95,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3389.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 889.4,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.38,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 20.327,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4919.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4291.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 19.284,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5185.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8576.2,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.95,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "68ffab6eb524fa36ef57420303f563d61ff174fb",
          "message": "fix(lowering): refuse unequal runs beside a null one (#316)\n\n* fix(lowering): report a missing table key whose value no row uses\n\nPolars 2 skips a `when` branch that no row in a chunk selects. A lookup held\nonly in such a branch never ran, so a key missing from its table was never\nreported: 1.1 stopped the run and 1.2.0 finished it.\n\nThe affected lowerings now calculate their operands before choosing between\nthem, wherever an operand can refuse. They are the power with a per-period\nexponent, present_value, the discount factor, previous_period and at_period\nwith a looked-up fill, fill_nan, list.slice, and a condition beside a null\nrun. A line without a lookup lowers as it did. Values and audit records are\nunchanged.\n\nServes \"Sharp knives, no magic\": a model with a gap in its table refuses to\nrun.\n\n* docs(changelog): number the missing-key entry\n\n* fix(lowering): report a missing key beside is_in, a written fill and a NaN test\n\nThree more lines chose between two answers before calculating them, so a key\nmissing from a table went unreported where no row used the rate:\n\n- `is_in` where every value is NaN\n- a per-period `fill_nan` with a rate looked up at a written key\n- a lookup's test joined by `&` or `|` to a comparison with NaN\n\nEach now calculates its operands first where one of them can refuse. The\ntests also check the values of a book whose policies choose differently.\n\nServes \"Sharp knives, no magic\": a model with a gap in its table refuses to run.\n\n* style(lowering): sort an import block\n\n* fix(audit): a chained when on a looked-up rate reads as the when written\n\nThe case is calculated before its null-run guard, so the guard reads both as\nheld fields. The reader compared the fields rather than what they hold, did\nnot know the guard, and the walk-through lost its first when. Also say in the\nchangelog which model can now stop.\n\n* test(audit): hold the whole text of a chained when on a looked-up rate\n\n* fix(lowering): refuse unequal runs beside a null one\n\nA per-period case is null for a policy where a run it reads is null, and\nPolars 2 does not calculate the kernel where every policy it holds is null\nthere, so its check that the runs are as long as each other was skipped.\n\n* docs(changelog): number the entry\n\n* fix(lowering): count a run an operation makes when checking lengths\n\nA slice or an abs() in a branch was not counted among the runs a case\nreads, so a branch cut shorter than the others was still answered with a\nnull beside a null run. Each operation now counts as a run of its own.",
          "timestamp": "2026-12-28T08:21:27+13:00",
          "tree_id": "d2c7d37adaff962dc3b622ef86507afcc8bee660",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/68ffab6eb524fa36ef57420303f563d61ff174fb"
        },
        "date": 1798399765100,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.48,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.358,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.188,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 42.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 226.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.276,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 204.9,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.79,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.443,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2257.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 268.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.076,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 481.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 271.6,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.69,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.845,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3514.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 661.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.81,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2624.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 889.9,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.34,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 27.028,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3699.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4273.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 24.255,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4122.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8576.9,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.9,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "856a6c74721aca52370ed6ba9c32f82cf711526b",
          "message": "fix(assumptions): name a calculated key by its dimension when it misses (#317)\n\n* fix(assumptions): name the value a per-period key missed\n\nA missing key that varies by period was shown as the policy's run of values\ncut short, `(attained_age=[45, 45, … 50])`, which could leave out the one the\ntable lacks. The message now gives the key in the period that missed,\n`(attained_age=48)`, and the same for a rate inside a StateGraph, whose\nrefusal no longer has to call the keys a sample.\n\nA key two lookups share arrives under a name Polars made up. It is named by\nthe table's own key column.\n\nServes \"LLM-shaped from the inside out\": the message says the next move.\n\n* docs(changelog): number the missing-value entry\n\n* style(tests): format the fold refusal test\n\n* fix(assumptions): compare missed keys before writing them out\n\nA book that lacks one age misses it once for every policy and period that\nreaches it, and each miss was formatted before it was found to be a repeat.\nThe values are now compared first, so refusing costs about what it did.\n\nDrops the special case for a key two lookups share: such a key already\narrives under the name it had, and the engine's own name was never shown for\nit. Adds tests for a null and a NaN key, and records the StateGraph wording.\n\nServes \"LLM-shaped from the inside out\": the message says the next move.\n\n* fix(assumptions): name a calculated key by its dimension when it misses\n\nA key such as af.issue_age + af.month // 12 took the name of its first\ncolumn, so a missing attained age was reported as an issue_age and sent\nthe reader to the wrong column. The message now names the table's\ndimension. A key that is a column, or a state graph's own value, keeps\nthe name the model wrote, and the lookup answers in the same column as\nbefore.\n\n* docs(changelog): number the entry\n\n* chore(version): 1.2.1, and gaspatchio-jax 0.3.1 pinned to it\n\nThe engine pins the core exactly, and the published gaspatchio-jax 0.3.0\npins gaspatchio==1.2.0, so gaspatchio[jax]==1.2.1 could not install\nwithout an engine that names 1.2.1. The engine's code is unchanged.\n\nThe lockfiles, the engine's coverage manifest, the conformance index that\nembeds it, and the tiers fixture with its seal move with the two numbers.\nNo dependency moves.\n\n* fix(assumptions): state which keys are renamed in a miss, and test two keys\n\nA miss on a calculated key changes the first line of the message too, and\ntwo calculated keys on one dimension now share it. The changelog said\nneither. An interpolated lookup reads the names as optional, as a plain\nlookup does.\n\n* fix(assumptions): drop needless borrows and add the missing licence line",
          "timestamp": "2026-12-28T09:06:34+13:00",
          "tree_id": "ea13458618e86bfaae22a01541259932c698582c",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/856a6c74721aca52370ed6ba9c32f82cf711526b"
        },
        "date": 1798402371590,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.374,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.283,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.146,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 54.8,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 227.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.942,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 8.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 202.5,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.45,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.335,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2985.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 270.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.541,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 648.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 269.5,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.6,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.119,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4719.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 669,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.019,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3312.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 887.7,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.42,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 20.217,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4946.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4222.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 19.163,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5218.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8574.6,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.95,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "856a6c74721aca52370ed6ba9c32f82cf711526b",
          "message": "fix(assumptions): name a calculated key by its dimension when it misses (#317)\n\n* fix(assumptions): name the value a per-period key missed\n\nA missing key that varies by period was shown as the policy's run of values\ncut short, `(attained_age=[45, 45, … 50])`, which could leave out the one the\ntable lacks. The message now gives the key in the period that missed,\n`(attained_age=48)`, and the same for a rate inside a StateGraph, whose\nrefusal no longer has to call the keys a sample.\n\nA key two lookups share arrives under a name Polars made up. It is named by\nthe table's own key column.\n\nServes \"LLM-shaped from the inside out\": the message says the next move.\n\n* docs(changelog): number the missing-value entry\n\n* style(tests): format the fold refusal test\n\n* fix(assumptions): compare missed keys before writing them out\n\nA book that lacks one age misses it once for every policy and period that\nreaches it, and each miss was formatted before it was found to be a repeat.\nThe values are now compared first, so refusing costs about what it did.\n\nDrops the special case for a key two lookups share: such a key already\narrives under the name it had, and the engine's own name was never shown for\nit. Adds tests for a null and a NaN key, and records the StateGraph wording.\n\nServes \"LLM-shaped from the inside out\": the message says the next move.\n\n* fix(assumptions): name a calculated key by its dimension when it misses\n\nA key such as af.issue_age + af.month // 12 took the name of its first\ncolumn, so a missing attained age was reported as an issue_age and sent\nthe reader to the wrong column. The message now names the table's\ndimension. A key that is a column, or a state graph's own value, keeps\nthe name the model wrote, and the lookup answers in the same column as\nbefore.\n\n* docs(changelog): number the entry\n\n* chore(version): 1.2.1, and gaspatchio-jax 0.3.1 pinned to it\n\nThe engine pins the core exactly, and the published gaspatchio-jax 0.3.0\npins gaspatchio==1.2.0, so gaspatchio[jax]==1.2.1 could not install\nwithout an engine that names 1.2.1. The engine's code is unchanged.\n\nThe lockfiles, the engine's coverage manifest, the conformance index that\nembeds it, and the tiers fixture with its seal move with the two numbers.\nNo dependency moves.\n\n* fix(assumptions): state which keys are renamed in a miss, and test two keys\n\nA miss on a calculated key changes the first line of the message too, and\ntwo calculated keys on one dimension now share it. The changelog said\nneither. An interpolated lookup reads the names as optional, as a plain\nlookup does.\n\n* fix(assumptions): drop needless borrows and add the missing licence line",
          "timestamp": "2026-12-27T20:06:34Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/856a6c74721aca52370ed6ba9c32f82cf711526b"
        },
        "date": 1798454388696,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.331,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.255,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.13,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 61.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 226.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.839,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 9.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 205.3,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.45,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.281,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3558.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 268.9,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.442,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 693.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 272.4,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5.13,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.687,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5927.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 663.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.772,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3607.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 890.7,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.64,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 15.948,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6270.4,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4303.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 18.24,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5482.5,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8577.6,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.14,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "84625a088c967d79b3fd437927b3753653724299",
          "message": "feat(skills): ship the agent skills in the wheel, with gspio skills (#319)\n\nThe wheel now carries the agent skills, so a machine that can reach only\nPyPI can install them. `gspio skills install` writes them where Claude Code,\nCopilot and the other supported agents read them, `status` says what is\ninstalled and what has been edited, and `list` names what the package holds.\n\nAn install records a hash of each file it writes, keeps a file that was\nedited, and refuses a report path that would replace an installed file. The\ninstalled index says what to do without uv, without a copy of the tutorials,\nor without a network. CI compares the skills in a built wheel with the tree's.",
          "timestamp": "2026-12-29T19:26:28+13:00",
          "tree_id": "3110a3fc76548ae6270da99f92542a5acff017d2",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/84625a088c967d79b3fd437927b3753653724299"
        },
        "date": 1798526018062,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.439,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.323,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.163,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 49.1,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 227.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.086,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 7.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 204.2,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.66,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.354,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2824.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 269,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.808,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 553.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 271.1,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5.11,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.145,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4662,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 659.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.495,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2861.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 889.3,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.63,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 20.342,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4915.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4378.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 21.681,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4612.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8576.2,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.07,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "07e4cf8c7441c23e4bd38ccf91f7afed1e8f93e5",
          "message": "chore(release): 1.2.2, and type a caught cell's shape as numpy 2.6 does (#320)\n\nThe engine's table lowering reads a caught cell's shape once and tests its\nlength, because numpy 2.6's stubs type a shape by its rank. Nothing changes\nat run time.\n\ngaspatchio 1.2.2 and gaspatchio-jax 0.3.2: the manifests, locks, engine pin,\nconformance index, coverage record and viewer fixture move together, and the\nchangelog heading takes its date.",
          "timestamp": "2026-12-29T21:43:37+13:00",
          "tree_id": "cad4d08c21890e24a786f4985fe02648320574c4",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/07e4cf8c7441c23e4bd38ccf91f7afed1e8f93e5"
        },
        "date": 1798534291614,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.474,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.358,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.191,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 41.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 226.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.286,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 6.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 206.4,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.73,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.443,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2257.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 268.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 2.098,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 476.6,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 273.1,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.74,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.813,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 3554.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 661.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.801,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2630.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 891.4,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.35,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 26.781,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 3734,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4197.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 24.32,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4111.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8578.2,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.91,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "b6b41c9d3894b5a35a552b2d7a5c3964c70b42c6",
          "message": "fix(cli): gspio skills replaces files whole and names what it did not ship (#321)\n\ninstall writes each file under a new name and moves it over the old one, so\na file that shares its content with another name, as in a snapshot made of\nhard links, is replaced and the other name keeps its content. A folder that\ncannot be written to stops the install before the first file.\n\nstatus names a file that neither the record nor the package accounts for, and\na place reached through a symbolic link, with exit status 1. install names\nthe same files and leaves them where they are.\n\nA record that is not a regular file, or is too deep to read, is a record that\ndoes not read. A report named by --output never replaces an installed file.\n\nThe 1.2.2 changelog heading is dated 2026-12-30.",
          "timestamp": "2026-12-30T09:37:05+13:00",
          "tree_id": "489c45854137da22536b643aaceeaed40132a6ae",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/b6b41c9d3894b5a35a552b2d7a5c3964c70b42c6"
        },
        "date": 1798577014908,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.383,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.287,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.149,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 53.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 227.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.96,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 8.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 202.1,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.44,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.341,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2932.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 270.4,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.578,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 633.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 268.7,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 4.63,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.142,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4668.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 659.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.979,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3356.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 887.1,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.39,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 20.238,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4941.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4299.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 19.463,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5138,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8574,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 0.96,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "57c7fa0b5d479753d07c05530a74fc4e2927fdc0",
          "message": "fix(mortality): hold a select period however it is written, and release 1.2.3 (#323)\n\nA select-ultimate table given its select period as a decimal, such as 5.0,\nnow stores the whole number. A period that is not a whole number is refused\nwhen the table is built. A table given 5.0 has the source_sha of one given 5,\nso its recorded identity moves; one given 5 keeps the identity it had.\n\ngspio skills reads an install record only as far as an install writes one. A\nrecord past that size, or with a name past the limits, does not read.",
          "timestamp": "2026-12-31T13:53:54+13:00",
          "tree_id": "b4fb55001d432b34473a8c2d11eb6ac4b93bcfdb",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/57c7fa0b5d479753d07c05530a74fc4e2927fdc0"
        },
        "date": 1798678803615,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.376,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.281,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.141,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 56.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 227.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.917,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 8.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 204,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.5,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.306,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3268,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 269.7,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.565,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 639,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 270.8,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5.11,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.842,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5428.9,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 663.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.002,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3331.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 889,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.63,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 17.461,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 5727,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4297.2,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 18.962,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5273.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8576.1,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.09,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "b9b3e4001dea248a2b5c92b4c7bfa8231b0f1038",
          "message": "chore(deps): lock pyarrow 27.0.0 (#324)\n\nBoth lock files held a pyarrow named in GHSA-9v8h-qqgm-4m35, first fixed in\n26.0.1. 27.0.0 is what an install without the lock resolves, so the tests run\non what a new install gets. The range the packages declare is unchanged.",
          "timestamp": "2026-12-31T16:13:12+13:00",
          "tree_id": "ddccf21ec324b8a6cdcc99f3820aa59aa2872c59",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/b9b3e4001dea248a2b5c92b4c7bfa8231b0f1038"
        },
        "date": 1798687227856,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.447,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.336,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.169,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 47.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 229.1,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 1.093,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 7.3,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 203.2,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.47,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.363,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 2754.8,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 270.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.841,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 543.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 270.3,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5.07,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 2.19,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 4566.2,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 663.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 3.457,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 2892.7,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 887.9,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.58,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 20.72,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 4826.3,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4235.8,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 22.006,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 4544.2,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8589.4,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.06,
            "unit": "x"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "1277725+mrmattwright@users.noreply.github.com",
            "name": "Matt Wright",
            "username": "mrmattwright"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "b64f5c98f3ae6a2cfbd0b1f88cbefed6cd4a3207",
          "message": "fix(grade): let the audit pass a model whose values leave the frame and return (#325)\n\n* fix(grade): let the audit pass a model whose values leave the frame and return\n\nCheck 1 could not be made for any model that comes back through\ncontinue_from= or assigns a Series. Those columns' identities are stamps over\ntheir values, which the audit file does not carry, so the deep validation\nwarns, and the grade counted the warning as not checked.\n\nCheck 3 already runs the model again and rebuilds those stamps. Check 1 now\nrests on it: it passes where the rebuilt graph agrees, and says on the audit\nline how many such columns there are. Where the graph does not agree it stays\nnot checked and points at check 3. The audit file, its fingerprints and\ngspio audit validate --deep are unchanged.\n\n* docs(changelog): number the entry\n\n* fix(grade): set the handed-over remark aside only where such a column is counted\n\nWhere the remark and the count disagreed, check 1 would have passed without\nthe graph condition and without saying so. Also covers an assigned Series end\nto end, and tells the reader to keep the row order fixed as well as the seed.",
          "timestamp": "2027-01-01T11:39:51+13:00",
          "tree_id": "b1cfc2d95ab4af079f643abd54b4c01453631d46",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/b64f5c98f3ae6a2cfbd0b1f88cbefed6cd4a3207"
        },
        "date": 1798757129326,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "gaspatchio-setup",
            "value": 0.326,
            "unit": "seconds"
          },
          {
            "name": "lifelib-setup",
            "value": 0.245,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-points",
            "value": 0.126,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/8-throughput",
            "value": 63.5,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/8-peak-memory",
            "value": 228.6,
            "unit": "MB"
          },
          {
            "name": "lifelib/8-points",
            "value": 0.815,
            "unit": "seconds"
          },
          {
            "name": "lifelib/8-throughput",
            "value": 9.8,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/8-peak-memory",
            "value": 203.2,
            "unit": "MB"
          },
          {
            "name": "speedup/8",
            "value": 6.47,
            "unit": "x"
          },
          {
            "name": "gaspatchio/1K-points",
            "value": 0.265,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/1K-throughput",
            "value": 3773.6,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/1K-peak-memory",
            "value": 269.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/1K-points",
            "value": 1.364,
            "unit": "seconds"
          },
          {
            "name": "lifelib/1K-throughput",
            "value": 733.1,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/1K-peak-memory",
            "value": 269.9,
            "unit": "MB"
          },
          {
            "name": "speedup/1K",
            "value": 5.15,
            "unit": "x"
          },
          {
            "name": "gaspatchio/10K-points",
            "value": 1.687,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/10K-throughput",
            "value": 5927.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/10K-peak-memory",
            "value": 665.3,
            "unit": "MB"
          },
          {
            "name": "lifelib/10K-points",
            "value": 2.633,
            "unit": "seconds"
          },
          {
            "name": "lifelib/10K-throughput",
            "value": 3797.9,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/10K-peak-memory",
            "value": 887,
            "unit": "MB"
          },
          {
            "name": "speedup/10K",
            "value": 1.56,
            "unit": "x"
          },
          {
            "name": "gaspatchio/100K-points",
            "value": 15.638,
            "unit": "seconds"
          },
          {
            "name": "gaspatchio/100K-throughput",
            "value": 6394.7,
            "unit": "points/sec"
          },
          {
            "name": "gaspatchio/100K-peak-memory",
            "value": 4483.5,
            "unit": "MB"
          },
          {
            "name": "lifelib/100K-points",
            "value": 17.273,
            "unit": "seconds"
          },
          {
            "name": "lifelib/100K-throughput",
            "value": 5789.4,
            "unit": "points/sec"
          },
          {
            "name": "lifelib/100K-peak-memory",
            "value": 8589.2,
            "unit": "MB"
          },
          {
            "name": "speedup/100K",
            "value": 1.1,
            "unit": "x"
          }
        ]
      }
    ]
  }
}