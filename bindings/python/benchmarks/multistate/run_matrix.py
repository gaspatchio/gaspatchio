# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

r"""Run the disabled life reserve benchmark matrix, one fresh process per cell.

Run from ``bindings/python``::

    .venv/bin/python benchmarks/multistate/run_matrix.py \
        --work-dir /path/to/scratch --results results.json
    .venv/bin/python benchmarks/multistate/run_matrix.py --tables results.json

Each cell runs ``bench_dlr.py`` in its own process, so a cell's memory is its
own: nothing an earlier cell allocated is carried into it. The child times its
own work; this process
reads the child's peak resident memory from the operating system when it
reaps it (``wait4``), warm-up included.

Limits, the same wherever the matrix runs, so two matrices are held to one
set (they were set for a 16 GB laptop with other work on it):

* a cell whose peak memory, projected from smaller books already measured,
  passes ``--skip-above-gb`` (10 GB) is not run (see ``projected_peak``);
* a run (the warm-up or one timed repeat) that takes longer than
  ``--run-limit-min`` (15 minutes) is stopped, and so is a process whose
  memory passes ``--kill-above-gb`` (12 GB);
* every skipped, stopped or refused cell is recorded with its reason.

Finished cells are appended to ``cells.jsonl`` in the work directory, so a
second run picks up where the first stopped.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import psutil

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

BENCH = Path(__file__).resolve().parent / "bench_dlr.py"
# The scripts a measurement depends on; each cell records their digests.
SCRIPTS = ("bench_dlr.py", "run_matrix.py", "numpy_fast.py")
PYTHON_ROOT = Path(__file__).resolve().parents[2]
if str(PYTHON_ROOT) not in sys.path:
    sys.path.insert(0, str(PYTHON_ROOT))

from benchmarks.multistate import bench_dlr  # noqa: E402 -- needs the path above

# One cell's record as written to ``cells.jsonl``: the cell, its status and,
# when it ran, the child's JSON result.
type Record = dict[str, Any]

MB = 1024 * 1024
POLL_S = 2.0
SIZES = (1_000, 10_000, 100_000)


@dataclass(frozen=True, slots=True)
class Cell:
    """One measurement: an engine on a book of ``n`` policies."""

    engine: str
    book: str
    n: int
    grid: str = "full"
    mode: str = "cohort"

    @property
    def key(self) -> str:
        """Name the cell, as it appears in the work directory."""
        return f"{self.engine}-{self.book}-{self.n}-{self.grid}-{self.mode}"

    def args(self, repeat: int) -> list[str]:
        """Return the ``bench_dlr.py`` command line for the cell."""
        args = [f"--engine={self.engine}", f"--n={self.n}", f"--repeat={repeat}"]
        if self.engine == "stategraph":
            args += [
                f"--book={self.book}",
                f"--grid={self.grid}",
            ]
            if self.mode == "per_policy_key":
                args.append("--per-policy-key")
        return args


def matrix(sizes: Sequence[int] = SIZES) -> list[Cell]:
    """Return the cells in the order they run: smaller books first.

    Cohort mode for both books on the full grid and pooled from 24 months;
    the per-policy key (every policy folded alone) at 1k on the full grid and
    at 1k and 10k pooled. The
    rated book's 60-month benefit period reads the months on claim past 24,
    so it is also run pooled from 60, the earliest month pooling is exact.
    """
    cells = []
    for n in sizes:
        for book, grids in (
            ("simple", ("full", "24")),
            ("rated", ("full", "24", "60")),
        ):
            cells += [Cell("stategraph", book, n, grid) for grid in grids]
            for grid in grids:
                if (n == sizes[0] and grid == "full") or (
                    n in sizes[:2] and grid != "full"
                ):
                    cells.append(Cell("stategraph", book, n, grid, "per_policy_key"))
    return [
        Cell("reference", "simple", 100, mode="-"),
        Cell("numpy", "simple", sizes[0], mode="-"),
        *cells,
        Cell("numpy", "simple", sizes[1], mode="-"),
    ]


# --- running one cell ----------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Limits:
    """When a cell is not run, or is stopped."""

    skip_above_mb: float
    kill_above_mb: float
    run_limit_s: float
    repeat: int


def run_cell(cell: Cell, limits: Limits, work: Path) -> Record:
    """Run one cell in a fresh process; return its result and its peak memory."""
    out_path = work / f"{cell.key}.json"
    log_path = work / f"{cell.key}.log"
    progress = work / f"{cell.key}.progress"
    progress.write_text("")
    # Taken as the cell starts, so an edit while it runs cannot be credited to it.
    scripts = scripts_sha256()
    started = time.time()
    stopped: str | None = None
    with out_path.open("w") as out, log_path.open("w") as log:
        proc = subprocess.Popen(  # noqa: S603 -- our own script, our own arguments
            [
                sys.executable,
                str(BENCH),
                *cell.args(limits.repeat),
                f"--progress={progress}",
            ],
            stdout=out,
            stderr=log,
            cwd=PYTHON_ROOT,
        )
        watched = psutil.Process(proc.pid)
        while True:
            pid, status, usage = os.wait4(proc.pid, os.WNOHANG)
            if pid:
                break
            if stopped is None:
                stopped = over_limit(watched, progress, started, limits)
                if stopped is not None:
                    proc.kill()
            time.sleep(POLL_S)
    proc.returncode = os.waitstatus_to_exitcode(status)
    peak = usage.ru_maxrss / MB if sys.platform == "darwin" else usage.ru_maxrss / 1024
    record: Record = {
        **asdict(cell),
        "peak_rss_mb": peak,
        "wall_s": time.time() - started,
        "started_at": datetime.fromtimestamp(started).astimezone().isoformat(),
        "scripts_sha256": scripts,
    }
    if stopped is not None:
        return record | {"status": "aborted", "reason": stopped}
    if proc.returncode != 0:
        return record | refusal(log_path.read_text())
    return record | {"status": "ok", "result": json.loads(out_path.read_text())}


def scripts_sha256() -> dict[str, str]:
    """Return the sha256 of each benchmark script, as it is when a cell runs."""
    here = Path(__file__).resolve().parent
    digests = {}
    for name in SCRIPTS:
        with (here / name).open("rb") as f:
            digests[name] = hashlib.file_digest(f, "sha256").hexdigest()
    return digests


def over_limit(
    watched: psutil.Process, progress: Path, started: float, limits: Limits
) -> str | None:
    """Return why a running cell must stop, or ``None`` while it is within limits."""
    try:
        rss = watched.memory_info().rss
    except psutil.NoSuchProcess:
        return None
    if rss > limits.kill_above_mb * MB:
        return (
            f"stopped: resident memory reached {rss / MB / 1024:.1f} GB, past the "
            f"{limits.kill_above_mb / 1024:.0f} GB limit"
        )
    last = max(started, progress.stat().st_mtime)
    if time.time() - last > limits.run_limit_s:
        return (
            f"stopped: one run took longer than {limits.run_limit_s / 60:.0f} minutes"
        )
    return None


def refusal(log: str) -> Record:
    """Read why the child failed from its log: a refusal, or another failure."""
    lines = [line for line in log.splitlines() if line.strip()]
    errors = [line for line in lines if "Error: " in line]
    message = errors[-1] if errors else (lines[-1] if lines else "no output")
    status = (
        "refused"
        if "ValidationError" in message
        or ("ComputeError" in message and "StateGraph" in message)
        else "failed"
    )
    return {"status": status, "reason": message.split("Error: ", 1)[-1]}


# --- skipping ------------------------------------------------------------------------


def projected_peak(cell: Cell, done: dict[str, Record]) -> tuple[float, str] | None:
    """Project the cell's peak memory from smaller books already measured.

    A cohort cell folds one row per cohort, so its memory has a part that
    follows the cohorts folded (``k``, which stops growing once every cohort is
    filled) and a part that follows the policies (``N``: the frame, its
    projection lists and the outputs). The per-policy part is the slope in
    ``N`` of the simple book's cohort cells on the same kind of grid, whose
    ``k`` is 36 at every size, through its two largest books measured up to
    this one's size; the per-group part is what is left of the
    same cell at its largest smaller book. For the simple book this is the
    straight line in ``N`` through its two largest smaller books.

    A per-policy-key cell folds one row per policy, so its memory is projected
    linearly in ``N``: through the two largest smaller books measured, or
    from the process's own baseline through the one.
    """
    own = measured(done, cell)
    if not own:
        return None
    if cell.engine == "stategraph" and cell.mode == "cohort":
        grid = "full" if cell.grid == "full" else "24"
        # The simple book runs first at each size, so it counts at this N too.
        simple = measured(done, Cell("stategraph", "simple", cell.n + 1, grid))
        if len(simple) >= 2:
            return by_groups_and_policies(cell, own[-1], simple[-2:])
    if len(own) >= 2:
        (n1, p1), (n2, p2) = ((int(r["n"]), float(r["peak_rss_mb"])) for r in own[-2:])
        peak = p2 + (p2 - p1) * (cell.n - n2) / (n2 - n1)
        how = (
            f"linear in N through {n1:,} ({p1 / 1024:.2f} GB) and "
            f"{n2:,} ({p2 / 1024:.2f} GB)"
        )
        return peak, how
    n1, p1 = int(own[0]["n"]), float(own[0]["peak_rss_mb"])
    base = float(own[0]["result"]["rss_mb"]["base"])
    peak = base + (p1 - base) * cell.n / n1
    how = (
        f"linear in N from the process baseline ({base / 1024:.2f} GB) through "
        f"{n1:,} ({p1 / 1024:.2f} GB)"
    )
    return peak, how


def by_groups_and_policies(
    cell: Cell, own: Record, simple: Sequence[Record]
) -> tuple[float, str]:
    """Project a cohort cell as baseline + per group x k + per policy x N."""
    (na, pa), (nb, pb) = ((int(r["n"]), float(r["peak_rss_mb"])) for r in simple)
    per_policy = (pb - pa) / (nb - na)
    n1, p1 = int(own["n"]), float(own["peak_rss_mb"])
    k1 = int(own["result"]["k"])
    base = float(own["result"]["rss_mb"]["base"])
    per_group = max(p1 - base - per_policy * n1, 0.0) / k1
    k2 = bench_dlr.basis_groups(bench_dlr.book(cell.book, cell.n), cell.book)
    peak = base + per_group * k2 + per_policy * cell.n
    how = (
        f"{base / 1024:.2f} GB baseline + {per_group:.2f} MB per basis group x "
        f"{k2:,} groups + {per_policy * 1024:.0f} KB per policy x {cell.n:,} "
        f"policies; per group from this cell at {n1:,}, per policy from the "
        f"simple book's cohort cells on the {simple[0]['grid']} grid at "
        f"{na:,} and {nb:,}"
    )
    return peak, how


def measured(done: dict[str, Record], like: Cell) -> list[Record]:
    """Return ``like`` as measured at smaller books, smallest first."""
    return sorted(
        (r for r in done.values() if r["status"] == "ok" and same_but_smaller(r, like)),
        key=lambda r: int(r["n"]),
    )


def same_but_smaller(record: Record, cell: Cell) -> bool:
    """Say whether ``record`` is ``cell`` at a smaller book."""
    return (
        record["engine"] == cell.engine
        and record["book"] == cell.book
        and record["grid"] == cell.grid
        and record["mode"] == cell.mode
        and int(record["n"]) < cell.n
    )


def not_run(cell: Cell, done: dict[str, Record], limits: Limits) -> Record | None:
    """Return the record of a cell that is not run, and why; ``None`` to run it."""
    smaller = [record for record in done.values() if same_but_smaller(record, cell)]
    for record in smaller:
        if record["status"] == "refused":
            return asdict(cell) | {
                "status": "refused",
                "reason": (
                    f"not run: the solve refused this declaration at N = "
                    f"{int(record['n']):,}, for a reason that does not depend on N"
                ),
            }
        if record["status"] in {"aborted", "skipped"}:
            return asdict(cell) | {
                "status": "skipped",
                "reason": f"not run: the same cell at N = {int(record['n']):,} was "
                f"{record['status']}",
            }
    projection = projected_peak(cell, done)
    if projection is None or projection[0] <= limits.skip_above_mb:
        return None
    peak, how = projection
    return asdict(cell) | {
        "status": "skipped",
        "projected_peak_rss_mb": peak,
        "projection": how,
        "reason": (
            f"not run: projected peak {peak / 1024:.1f} GB is above "
            f"{limits.skip_above_mb / 1024:.0f} GB ({how})"
        ),
    }


# --- the matrix ----------------------------------------------------------------------


def load(path: Path) -> dict[str, Record]:
    """Read the finished cells, by key."""
    if not path.exists():
        return {}
    records = [json.loads(line) for line in path.read_text().splitlines() if line]
    return {Cell(**{k: r[k] for k in Cell.__slots__}).key: r for r in records}


def agreement(work: Path) -> Record:
    """Check the NumPy baseline against the per-cell reference, in its own process."""
    done = subprocess.run(  # noqa: S603 -- our own script, our own arguments
        [sys.executable, str(BENCH), "--n=100", "--agreement"],
        capture_output=True,
        text=True,
        check=True,
        cwd=PYTHON_ROOT,
    )
    (work / "agreement.json").write_text(done.stdout)
    return cast("Record", json.loads(done.stdout))


def run_matrix(cells: Iterable[Cell], limits: Limits, work: Path) -> dict[str, Record]:
    """Run every cell not already finished, writing each as it finishes."""
    path = work / "cells.jsonl"
    done = load(path)
    for cell in cells:
        if cell.key in done:
            continue
        record = not_run(cell, done, limits)
        if record is None:
            projection = projected_peak(cell, done)
            record = run_cell(cell, limits, work)
            if projection is not None:
                # Kept beside the measurement, to show how good the rule is.
                record["projected_peak_rss_mb"], record["projection"] = projection
        done[cell.key] = record
        with path.open("a") as f:
            f.write(json.dumps(record) + "\n")
        sys.stdout.write(f"{cell.key}: {record['status']} {record.get('reason', '')}\n")
        sys.stdout.flush()
    return done


def write_results(  # noqa: PLR0913 -- what the results file records, each named
    cells_run: Sequence[Cell],
    done: dict[str, Record],
    agreed: Record,
    results: Path,
    *,
    limits: Limits,
    started_at: str,
) -> None:
    """Write the results: the environment once, then every cell in matrix order.

    The build digest, the commit, whether the working tree was dirty and the
    scripts' digests are each recorded as the set seen across the cells that
    ran. A set of more than one means the cells did not all run on the same
    code: the file is still written, so the runs are not lost, and then the
    run exits non-zero naming what differed.

    Raises:
        SystemExit: If the cells did not all run on the same code.

    """
    ran = [r for r in done.values() if r["status"] == "ok"]
    environment = ran[0]["result"]["environment"] if ran else {}
    cells = []
    for cell in cells_run:
        record = dict(done[cell.key])
        if "result" in record:
            record["result"] = {
                k: v for k, v in record["result"].items() if k != "environment"
            }
        cells.append(record)
    seen = {
        "so_sha256_all_cells": {r["result"]["environment"]["so_sha256"] for r in ran},
        "git_sha_all_cells": {r["result"]["environment"]["git_sha"] for r in ran},
        "git_dirty_all_cells": {r["result"]["environment"]["git_dirty"] for r in ran},
        "scripts_sha256_all_cells": {
            json.dumps(r["scripts_sha256"], sort_keys=True)
            for r in ran
            if "scripts_sha256" in r
        },
    }
    differs = {name: values for name, values in seen.items() if len(values) > 1}
    payload = {
        "started_at": started_at,
        "environment": environment,
        **{
            name: sorted(values, key=str)
            if name != "scripts_sha256_all_cells"
            else [json.loads(v) for v in sorted(values)]
            for name, values in seen.items()
        },
        "limits": {
            "skip_above_gb": limits.skip_above_mb / 1024,
            "kill_above_gb": limits.kill_above_mb / 1024,
            "run_limit_min": limits.run_limit_s / 60,
            "repeat": limits.repeat,
            "warm_up": "one untimed run in the same process",
        },
        "agreement": agreed,
        "cells": cells,
    }
    results.write_text(json.dumps(payload, indent=1) + "\n")
    if differs:
        listed = "; ".join(
            f"{name}: {sorted(v, key=str)}" for name, v in differs.items()
        )
        msg = (
            f"the cells did not all run on the same code ({listed}). The results "
            f"are written to {results}, but its figures do not come from one build."
        )
        raise SystemExit(msg)


# --- tables --------------------------------------------------------------------------


def seconds(value: float) -> str:
    """Format seconds for a table: three significant figures."""
    return f"{value:.3g}"


def gb(mb: float) -> str:
    """Format megabytes as gigabytes."""
    return f"{mb / 1024:.2f}"


def short(reason: str) -> str:
    """Shorten a reason for a table cell: its first sentence."""
    return reason.split(". ", 1)[0].removeprefix("StateGraph 'ip': ")


def timing_row(record: Record) -> str:
    """One row of a book's timing table."""
    r = record["result"]
    return (
        f"| {record['n']:,} | {r['k']} | {r['basis_groups']} | {record['grid']} | "
        f"{record['mode']} | {seconds(r['model_s']['median'])} | {seconds(r['model_s']['min'])} | "
        f"{seconds(r['fixed_cost_s']['median'])} | "
        f"{gb(r['rss_mb']['peak_through_warm_up'])} | {gb(record['peak_rss_mb'])} |"
    )


def phase_row(record: Record) -> str:
    """One row of a book's where-the-time-goes table, medians in seconds."""
    r = record["result"]
    p = {label: v["median"] for label, v in r["phases_s"].items()}
    collect = r["collect_s"]["median"]
    assign = r["assign_dlr_s"]["median"] + r["assign_benefit_s"]["median"]
    cells = r["cells_per_clocked_read"]
    return (
        f"| {record['n']:,} | {record['grid']} | {record['mode']} | "
        f"{cells['rows_solved']:,} | {cells['folded'] / 1e6:.1f} | "
        f"{cells['checked'] / 1e6:.1f} | {seconds(assign)} | {seconds(p['build'])} | "
        f"{seconds(collect)} | {seconds(p['fold'])} | {seconds(p['slices'])} | "
        f"{seconds(collect - p['fold'])} |"
    )


def tables(results: Path) -> str:
    """Return the markdown tables for the results file."""
    payload = json.loads(results.read_text())
    lines: list[str] = []
    for book in ("simple", "rated"):
        records = [
            c
            for c in payload["cells"]
            if c["engine"] == "stategraph" and c["book"] == book
        ]
        lines += [
            f"### {book}",
            "",
            (
                "| N | k | basis groups | grid | mode | model median s | model min s "
                "| fixed cost s | peak RSS, first run GB | peak RSS, process GB |"
            ),
            "|---:|---:|---:|---|---|---:|---:|---:|---:|---:|",
        ]
        for record in records:
            if record["status"] == "ok":
                lines.append(timing_row(record))
            else:
                lines.append(
                    f"| {record['n']:,} | | | {record['grid']} | {record['mode']} | "
                    f"{record['status']}: {short(record['reason'])} | | | | |"
                )
        lines += [
            "",
            (
                "| N | grid | key | cohorts | cells folded (M) | cells checked (M) "
                "| assign s | of which build s | af.collect() s | fold s "
                "| of which slices s | the rest of collect s |"
            ),
            "|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        lines += [phase_row(r) for r in records if r["status"] == "ok"]
        lines.append("")
    lines += [
        "### baselines",
        "",
        "| engine | N | median s | min s | peak RSS, process GB | sum of DLR |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for record in payload["cells"]:
        if record["engine"] == "stategraph" or record["status"] != "ok":
            continue
        r = record["result"]
        lines.append(
            f"| {record['engine']} | {record['n']:,} | "
            f"{seconds(r['model_s']['median'])} | {seconds(r['model_s']['min'])} | "
            f"{gb(record['peak_rss_mb'])} | {r['dlr_sum']:.10e} |"
        )
    return "\n".join(lines) + "\n"


# --- the command line ----------------------------------------------------------------


def parse(argv: Sequence[str] | None) -> argparse.Namespace:
    """Read the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--work-dir", type=Path, help="logs and finished cells")
    parser.add_argument("--results", type=Path, help="the results JSON to write")
    parser.add_argument("--tables", type=Path, help="print tables for a results file")
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument(
        "--sizes",
        type=lambda text: tuple(int(n) for n in text.split(",")),
        default=SIZES,
        help="book sizes, smallest first, comma-separated",
    )
    parser.add_argument("--skip-above-gb", type=float, default=10.0)
    parser.add_argument("--kill-above-gb", type=float, default=12.0)
    parser.add_argument("--run-limit-min", type=float, default=15.0)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    """Run the matrix and write the results, or print tables for a results file."""
    args = parse(argv)
    if args.tables is not None:
        sys.stdout.write(tables(args.tables))
        return
    if args.work_dir is None or args.results is None:
        msg = "give --work-dir and --results to run the matrix, or --tables FILE"
        raise SystemExit(msg)
    args.work_dir.mkdir(parents=True, exist_ok=True)
    limits = Limits(
        skip_above_mb=args.skip_above_gb * 1024,
        kill_above_mb=args.kill_above_gb * 1024,
        run_limit_s=args.run_limit_min * 60,
        repeat=args.repeat,
    )
    started_at = datetime.now().astimezone().isoformat()
    agreed = agreement(args.work_dir)
    cells = matrix(args.sizes)
    done = run_matrix(cells, limits, args.work_dir)
    write_results(
        cells, done, agreed, args.results, limits=limits, started_at=started_at
    )


if __name__ == "__main__":
    main()
