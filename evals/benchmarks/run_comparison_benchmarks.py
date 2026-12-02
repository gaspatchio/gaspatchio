# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Gaspatchio against lifelib, on the same work, at 8 / 1K / 10K / 100K policies.

Runs the Level 4 tutorial model against lifelib's IntegratedLife reference and
publishes, per size, the median time and peak process memory of each engine
and the speed-up. A comparison is only a comparison when both engines do the
same work, so:

- every policy is projected to the end of its term in both engines: gaspatchio
  gets a horizon covering the file's longest term, and lifelib's own monthly
  fund returns, which run long enough for it;
- every size above eight policies runs on generated policies that are inside
  their term and inside the mortality table
  (``generate_model_points.py --for-comparison``);
- the two engines' present values are compared policy by policy in the same
  run (``comparison_agreement.py``), and the job fails when they differ;
- each engine at each size runs in a process of its own
  (``comparison_one.py``), so its peak resident memory is its own;
- each size runs ``--repeats`` times, the engines alternating, and the medians
  are published.

Output files (relative to this script):
    comparison_results/comparison-results.json  -- every measurement, the
        agreement at each size, and the machine
    comparison_results/benchmark-results.json   -- the flat array for
        benchmark-action

Usage:
    cd bindings/python
    uv run --group benchmark python ../../evals/benchmarks/generate_model_points.py --for-comparison
    uv run --group benchmark python ../../evals/benchmarks/run_comparison_benchmarks.py
    uv run --group benchmark python ../../evals/benchmarks/run_comparison_benchmarks.py --max-scale 8

Exits 1, after writing the results, when any size did not show the two
engines agreeing.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import polars as pl

_BENCH_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _BENCH_DIR.parent.parent
_TUTORIAL_DIR = _REPO_ROOT / "tutorial"
GENERATED_DIR = _BENCH_DIR / "model_points"
_OUTPUT_DIR = _BENCH_DIR / "comparison_results"
_ONE = _BENCH_DIR / "comparison_one.py"

L4_BASE_DIR = _TUTORIAL_DIR / "level-4-lifelib" / "base"
_L4_MODEL_PATH = L4_BASE_DIR / "model.py"

# Make the repo root importable so `evals.benchmarks.*` resolves when this
# script is invoked from any cwd (e.g. bindings/python/ in CI).
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from evals.benchmarks._benchmarks_dir import _resolve_benchmarks_dir
from evals.benchmarks.comparison_agreement import agreement

_ALL_SCALES = [8, 1_000, 10_000, 100_000]

# Per-measurement timeout in seconds (45 min).
_DEFAULT_TIMEOUT_S = 45 * 60
_DEFAULT_REPEATS = 3


def lifelib_mp_csv(benchmarks: Path) -> Path:
    """Return the 2023Q4IF model-point CSV lifelib reads for run_id=2."""
    return benchmarks / "model_point_data" / "model_point_2023Q4IF_GMXB.csv"


def lifelib_workspace(source: Path, work: Path) -> Path:
    """Copy the benchmarks checkout into ``work`` and return the copy.

    The run rewrites lifelib's model points at each size, and lifelib's setup
    patches its scenario count in place. On a copy, a run killed outright --
    where no restore runs -- leaves the checkout as it was.
    """
    copy = work / source.name
    shutil.copytree(source, copy, ignore=shutil.ignore_patterns(".git"))
    return copy


def points_for(scale: int) -> Path:
    """Return the model-point file a size runs on.

    Eight policies are the tutorial's own, which lifelib already reads. Every
    larger size runs on generated policies: the tutorial's own 1,000-policy
    file has 60-year terms that run past the mortality table, and its
    10,000-policy file holds policies already past their term.
    """
    if scale <= 10:
        return L4_BASE_DIR / "model_points.parquet"
    return GENERATED_DIR / f"comparison_l4_{scale // 1000}k.parquet"


def horizon_months(points: pl.DataFrame) -> int:
    """Return a projection horizon that reaches the end of every policy's term."""
    return int(points.get_column("policy_term").max()) * 12  # type: ignore[arg-type]


def summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Return one engine's figures at one size: the medians, and every run."""
    times = [r["time_s"] for r in records]
    peaks = [r["peak_rss_mb"] for r in records]
    return {
        "time_s": round(statistics.median(times), 3),
        "peak_rss_mb": round(statistics.median(peaks), 1),
        "setup_s": round(statistics.median(r["setup_s"] for r in records), 3),
        "runs": len(records),
        "times_s": times,
        "peaks_rss_mb": peaks,
    }


def _label(scale: int) -> str:
    return f"{scale // 1000}K" if scale >= 1_000 else str(scale)


def _speedup(gaspatchio: dict[str, Any], lifelib: dict[str, Any]) -> float:
    return (
        round(lifelib["time_s"] / gaspatchio["time_s"], 2)
        if gaspatchio["time_s"] > 0
        else 0.0
    )


def flat_entries(scales: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return the flat array benchmark-action stores, one entry per figure.

    The time, throughput and speed-up names are the series published before
    rc4, so the charts continue; peak memory is new beside them.
    """
    flat: list[dict[str, Any]] = []
    setups = {
        engine: entry[engine]["setup_s"]
        for entry in scales
        for engine in ("gaspatchio", "lifelib")
        if entry.get(engine)
    }
    for engine, value in setups.items():
        flat.append({"name": f"{engine}-setup", "unit": "seconds", "value": value})
    for entry in scales:
        label = entry["label"]
        if entry.get("error"):
            for engine in ("gaspatchio", "lifelib"):
                flat.append(
                    {"name": f"{engine}/{label}-points", "unit": "seconds", "value": -1}
                )
            continue
        for engine in ("gaspatchio", "lifelib"):
            figures = entry[engine]
            flat.append(
                {
                    "name": f"{engine}/{label}-points",
                    "unit": "seconds",
                    "value": figures["time_s"],
                }
            )
            flat.append(
                {
                    "name": f"{engine}/{label}-throughput",
                    "unit": "points/sec",
                    "value": round(entry["scale"] / figures["time_s"], 1)
                    if figures["time_s"] > 0
                    else 0.0,
                }
            )
            flat.append(
                {
                    "name": f"{engine}/{label}-peak-memory",
                    "unit": "MB",
                    "value": figures["peak_rss_mb"],
                }
            )
        flat.append(
            {
                "name": f"speedup/{label}",
                "unit": "x",
                "value": _speedup(entry["gaspatchio"], entry["lifelib"]),
            }
        )
    return flat


def why_it_fails(scales: list[dict[str, Any]]) -> list[str]:
    """Return one line per size that did not show the two engines agreeing."""
    reasons = []
    for entry in scales:
        found = entry.get("agreement")
        if entry.get("error"):
            reasons.append(f"{entry['label']}: no comparison ({entry['error']}).")
        elif found is None:
            reasons.append(f"{entry['label']}: no comparison was made.")
        elif not found["agree"]:
            reasons.append(
                f"{entry['label']}: {found['over']:,} of {found['values']:,} present values "
                "differ beyond the tolerance, or a policy is missing from one engine."
            )
    return reasons


def _collect_hardware_metadata() -> dict[str, Any]:
    ram_gb: float | None = None
    try:
        pages = os.sysconf("SC_PHYS_PAGES")  # type: ignore[attr-defined]
        page_size = os.sysconf("SC_PAGE_SIZE")  # type: ignore[attr-defined]
        ram_gb = round(pages * page_size / 1024**3, 1)
    except (AttributeError, ValueError):
        pass
    return {
        "runner_name": os.environ.get("RUNNER_NAME", "local"),
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "cpu_count": os.cpu_count(),
        "ram_gb": ram_gb,
        "polars_max_threads": os.environ.get("POLARS_MAX_THREADS"),
    }


def _measure(arguments: list[str], record: Path, timeout_s: int) -> dict[str, Any]:
    """Run one measurement in a fresh process and return its record."""
    ran = subprocess.run(
        [sys.executable, str(_ONE), *arguments],
        capture_output=True,
        text=True,
        timeout=timeout_s,
        check=False,
    )
    if ran.returncode != 0 or not record.is_file():
        msg = f"{arguments[0]} failed (exit {ran.returncode}): {ran.stderr[-1500:]}"
        raise RuntimeError(msg)
    return json.loads(record.read_text())


def _run_scale(
    scale: int,
    work: Path,
    returns: Path,
    months: int,
    repeats: int,
    timeout_s: int,
    lifelib_points: tuple[Path, Path],
) -> dict[str, Any]:
    label = _label(scale)
    entry: dict[str, Any] = {
        "scale": scale,
        "label": label,
        "gaspatchio": None,
        "lifelib": None,
        "agreement": None,
        "error": None,
    }
    points = points_for(scale)
    if not points.exists():
        entry["error"] = (
            f"missing: {points} (run generate_model_points.py --for-comparison)"
        )
        return entry
    frame = pl.read_parquet(points)
    horizon = horizon_months(frame)
    entry["policies"] = frame.height
    entry["projection_months"] = horizon
    if horizon > months:
        entry["error"] = (
            f"the horizon ({horizon} months) is longer than lifelib's returns ({months} months)"
        )
        return entry
    csv, its_own = lifelib_points
    if scale > 10:
        print(f"  lifelib reads {points.name} as its model points", file=sys.stderr)
        frame.write_csv(csv)
    else:
        shutil.copy2(its_own, csv)

    records: dict[str, list[dict[str, Any]]] = {"gaspatchio": [], "lifelib": []}
    for rep in range(1, repeats + 1):
        engines = ("gaspatchio", "lifelib") if rep % 2 else ("lifelib", "gaspatchio")
        for engine in engines:
            record = work / f"{engine}-{label}-{rep}.json"
            values = work / f"{engine}-{label}-{rep}.parquet"
            arguments = [engine, "--record", str(record), "--values", str(values)]
            if engine == "gaspatchio":
                arguments += [
                    "--model",
                    str(_L4_MODEL_PATH),
                    "--points",
                    str(points),
                    "--projection-months",
                    str(horizon),
                    "--returns",
                    str(returns),
                ]
            print(f"  [{engine}/{label} run {rep}] ", file=sys.stderr, end="")
            try:
                said = _measure(arguments, record, timeout_s)
            except subprocess.TimeoutExpired:
                entry["error"] = f"timeout after {timeout_s}s"
                print("TIMEOUT", file=sys.stderr)
                return entry
            except RuntimeError as failed:
                entry["error"] = str(failed)
                print(f"FAILED\n{failed}", file=sys.stderr)
                return entry
            records[engine].append(said)
            print(f"{said['time_s']}s  peak={said['peak_rss_mb']}MB", file=sys.stderr)
        if rep == 1:
            found = agreement(
                pl.read_parquet(work / f"gaspatchio-{label}-1.parquet"),
                pl.read_parquet(work / f"lifelib-{label}-1.parquet"),
            )
            entry["agreement"] = found
            print(
                f"  Agreement: {'yes' if found['agree'] else 'NO'}  "
                f"({found['values'] - found['over']:,} of {found['values']:,} values, "
                f"worst {found['worst_pct']:.2e} %)",
                file=sys.stderr,
            )
    entry["gaspatchio"] = summary(records["gaspatchio"])
    entry["lifelib"] = summary(records["lifelib"])
    entry["versions"] = {
        key: records[engine][0][key]
        for engine, keys in (
            ("gaspatchio", ("gaspatchio", "polars", "threads")),
            ("lifelib", ("lifelib", "modelx")),
        )
        for key in keys
    }
    entry["speedup"] = _speedup(entry["gaspatchio"], entry["lifelib"])
    print(f"  Speedup (medians): {entry['speedup']}x", file=sys.stderr)
    return entry


def main() -> None:
    """Run the comparison at every size, write the results, and fail on disagreement."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--max-scale",
        type=int,
        default=100_000,
        help="Largest size to run (default: 100000)",
    )
    parser.add_argument(
        "--repeats",
        type=int,
        default=_DEFAULT_REPEATS,
        help=f"Runs per engine per size (default: {_DEFAULT_REPEATS})",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=_DEFAULT_TIMEOUT_S,
        help=f"Per-measurement timeout, s (default: {_DEFAULT_TIMEOUT_S})",
    )
    args = parser.parse_args()
    scales = [s for s in _ALL_SCALES if s <= args.max_scale]
    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    hardware = _collect_hardware_metadata()
    print(
        f"runner={hardware['runner_name']}  cpus={hardware['cpu_count']}  "
        f"ram={hardware['ram_gb']}GB  py={hardware['python_version']}",
        file=sys.stderr,
    )

    results: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="lifelib-comparison-") as scratch:
        work = Path(scratch)
        benchmarks = lifelib_workspace(_resolve_benchmarks_dir(), work)
        # The measurements' processes read lifelib from the copy.
        os.environ["GASPATCHIO_BENCHMARKS_DIR"] = str(benchmarks)
        its_own = work / "lifelib-own-points.csv"
        shutil.copy2(lifelib_mp_csv(benchmarks), its_own)
        returns = work / "lifelib-returns.parquet"
        print("[setup] Reading lifelib's own fund returns ...", file=sys.stderr)
        subprocess.run(
            [sys.executable, str(_ONE), "lifelib-returns", "--out", str(returns)],
            check=True,
            timeout=args.timeout,
        )
        months = pl.read_parquet(returns).height
        for scale in scales:
            print(
                f"\n{'=' * 60}\nScale: {scale:,} policies\n{'=' * 60}",
                file=sys.stderr,
            )
            results.append(
                _run_scale(
                    scale,
                    work,
                    returns,
                    months,
                    args.repeats,
                    args.timeout,
                    (lifelib_mp_csv(benchmarks), its_own),
                )
            )

    full = {"hardware": hardware, "repeats": args.repeats, "scales": results}
    flat = flat_entries(results)
    (_OUTPUT_DIR / "comparison-results.json").write_text(json.dumps(full, indent=2))
    (_OUTPUT_DIR / "benchmark-results.json").write_text(json.dumps(flat, indent=2))
    print(json.dumps(flat, indent=2))

    reasons = why_it_fails(results)
    if reasons:
        print(
            "\nThe two engines were not shown to agree, so these figures compare unequal work:",
            file=sys.stderr,
        )
        for reason in reasons:
            print(f"  {reason}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
