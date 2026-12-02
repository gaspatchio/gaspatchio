# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""One measurement of the lifelib comparison, in a process of its own.

Peak memory is the process's peak resident set, which counts Polars' and
modelx's native buffers as well as Python's own allocations (``tracemalloc``
counts only the last). A peak is a peak over the process's life, so each
engine at each size is measured in a fresh process: one run cannot carry
another's peak.

Usage (the orchestrator, ``run_comparison_benchmarks.py``, calls these)::

    comparison_one.py gaspatchio --model M --points P --record R.json --values V.parquet
        [--projection-months N] [--returns RETURNS.parquet] [--warmup W.parquet]
    comparison_one.py lifelib --record R.json --values V.parquet
    comparison_one.py lifelib-returns --out RETURNS.parquet

The lifelib commands read the model points the orchestrator put in the
benchmarks checkout (``GASPATCHIO_BENCHMARKS_DIR``).
"""

from __future__ import annotations

import argparse
import gc
import importlib.util
import json
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any

import polars as pl

_BENCH_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _BENCH_DIR.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from evals.benchmarks.comparison_agreement import PAIRS


def peak_rss_mb() -> float:
    """Return this process's peak resident memory so far, in MB.

    On Linux this is ``VmHWM`` from ``/proc/self/status``, which starts afresh
    with each new program. ``ru_maxrss`` does not: a child started after its
    parent peaked reports the parent's peak as its own.
    """
    if sys.platform == "win32":
        import psutil

        return round(psutil.Process().memory_info().peak_wset / 2**20, 1)
    status = Path("/proc/self/status")
    if status.is_file():
        for line in status.read_text().splitlines():
            if line.startswith("VmHWM:"):
                return round(int(line.split()[1]) / 2**10, 1)
    import resource

    # macOS reports bytes; anything else without /proc, kilobytes.
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(peak / (2**20 if sys.platform == "darwin" else 2**10), 1)


def _rss_mb() -> float:
    import psutil

    return round(psutil.Process().memory_info().rss / 2**20, 1)


def _load(path: Path, name: str) -> ModuleType:
    if str(path.parent) not in sys.path:
        sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"Cannot load {path}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _gaspatchio(args: argparse.Namespace) -> dict[str, Any]:
    t0 = time.perf_counter()
    import gaspatchio
    from gaspatchio import ActuarialFrame

    model = _load(Path(args.model), "l4_model_comparison")
    record: dict[str, Any] = {
        "engine": "gaspatchio",
        "setup_s": round(time.perf_counter() - t0, 3),
        "gaspatchio": gaspatchio.__version__,
        "polars": pl.__version__,
        "threads": pl.thread_pool_size(),
    }
    kwargs: dict[str, Any] = {}
    if args.projection_months is not None:
        kwargs["projection_months"] = args.projection_months
    if args.returns is not None:
        kwargs["scenario_returns_override"] = pl.read_parquet(args.returns)
    record["projection_months"] = kwargs.get(
        "projection_months", model.PROJECTION_MONTHS
    )
    record["returns"] = "lifelib's own" if args.returns else "the tutorial's"

    # Warm the process before the timed run (gh#91): the first collect() pays
    # one-time engine and thread-pool costs. Untimed, result discarded.
    warmup = Path(args.warmup or Path(args.model).parent / "model_points.parquet")
    t0 = time.perf_counter()
    model.main(ActuarialFrame(pl.read_parquet(warmup)), **kwargs).collect()
    record["warmup_s"] = round(time.perf_counter() - t0, 3)

    points = pl.read_parquet(args.points)
    gc.collect()
    record["rss_before_mb"] = _rss_mb()
    t0 = time.perf_counter()
    result = model.main(ActuarialFrame(points), **kwargs).collect()
    record["time_s"] = round(time.perf_counter() - t0, 3)
    record["peak_rss_mb"] = peak_rss_mb()
    record["policies"] = points.height
    result.select("point_id", *PAIRS).write_parquet(args.values)
    return record


def _lifelib_context() -> tuple[ModuleType, dict[str, Any]]:
    runner = _load(_BENCH_DIR / "lifelib_runner.py", "lifelib_runner")
    return runner, runner.setup_lifelib(num_scenarios=1)


def _lifelib(args: argparse.Namespace) -> dict[str, Any]:
    import lifelib
    import modelx

    runner, context = _lifelib_context()
    try:
        record: dict[str, Any] = {
            "engine": "lifelib",
            "setup_s": context["setup_time_s"],
            "lifelib": lifelib.__version__,
            "modelx": modelx.__version__,
        }
        gc.collect()
        record["rss_before_mb"] = _rss_mb()
        t0 = time.perf_counter()
        result = context["model"].Run[2].GMXB.result_pv()
        record["time_s"] = round(time.perf_counter() - t0, 3)
        record["peak_rss_mb"] = peak_rss_mb()
        values = pl.from_pandas(result.reset_index())
        values = values.rename({c: str(c) for c in values.columns})
        record["policies"] = values.height
        values.select("point_id", *PAIRS.values()).write_parquet(args.values)
    finally:
        runner.teardown_lifelib(context)
    return record


def _lifelib_returns(args: argparse.Namespace) -> dict[str, Any]:
    """Write lifelib's own monthly fund returns (scenario 1) as t, FUND1..FUND6.

    lifelib generates its returns to 1,800 months; the tutorial ships 180,
    too few for a horizon that covers every policy's term. Giving gaspatchio
    lifelib's own returns makes the two engines project the same funds.
    """
    runner, context = _lifelib_context()
    try:
        gmxb = context["model"].Run[2].GMXB
        returns = gmxb.scen_data(
            gmxb.date_id(), gmxb.fixed_params()["sens_int_rate"]
        ).return_mth()
        frame = pl.from_pandas(returns.loc[1].reset_index())
        frame = frame.rename({c: str(c) for c in frame.columns})
        frame.write_parquet(args.out)
    finally:
        runner.teardown_lifelib(context)
    return {"engine": "lifelib-returns", "months": frame.height}


def main(argv: list[str] | None = None) -> None:
    """Run one measurement and write its record."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    engines = parser.add_subparsers(dest="engine", required=True)

    gsp = engines.add_parser("gaspatchio")
    gsp.add_argument("--model", required=True)
    gsp.add_argument("--points", required=True)
    gsp.add_argument("--record", required=True)
    gsp.add_argument("--values", required=True)
    gsp.add_argument("--projection-months", type=int, default=None)
    gsp.add_argument("--returns", default=None)
    gsp.add_argument("--warmup", default=None)

    lib = engines.add_parser("lifelib")
    lib.add_argument("--record", required=True)
    lib.add_argument("--values", required=True)

    ret = engines.add_parser("lifelib-returns")
    ret.add_argument("--out", required=True)

    args = parser.parse_args(argv)
    if args.engine == "lifelib-returns":
        _lifelib_returns(args)
        return
    run = _gaspatchio if args.engine == "gaspatchio" else _lifelib
    record = run(args)
    Path(args.record).write_text(json.dumps(record, indent=1))


if __name__ == "__main__":
    main()
