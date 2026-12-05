# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

r"""Time the disabled life reserve of a synthetic income protection book.

One measurement per process. Run from ``bindings/python``::

    .venv/bin/python benchmarks/multistate/bench_dlr.py \
        --n 1000 --grid full --book simple --repeat 3

The model is the one ``tests/multistate/test_dlr_gates.py`` reconciles to the
per-cell reference: active, disabled, lapsed, dead and off claim, disablement,
lapse and death by attained age, claim termination select by age at claim and
months on claim for 24 months and ultimate by attained age after, the benefit
paid at the start of each month on claim, discounted at 4% a year.

Books:

* ``simple``: ``ip_basis.model_points(n)``, issue ages 25 to 60 and three
  benefit levels; the fold's cohorts are the issue ages, at most 36.
* ``rated``: the same policies, each also given a sex (claim termination
  x 0.9 for females), an occupation class (disablement x 0.8, 1.0, 1.3 or
  1.8) and a benefit period of 24 months, 60 months or to expiry, read
  through ``pattern=when(on_claim < af.benefit_period_months)...``; up to
  864 cohorts.

``--grid full`` keeps every month on claim on its own rung; ``--grid K``
declares ``g.clock("disabled", ultimate_after=K)``.

What is timed, after one untimed warm-up and then ``--repeat`` times:

* the model: build the frame and its projection, declare the graph, assign
  ``held_reserve(state="disabled", discount=0.04)`` and ``cashflow("benefit")``
  -- which build the plan; nothing folds yet -- and ``af.collect()``, which
  folds the cohorts once for both (the discounted fold answers the benefit's
  cash too);
* the fixed cost beside it: ``ActuarialFrame(book)``, ``projection.set`` and
  ``af.collect()`` with no model.

``--per-policy-key`` gives every policy a column the incidence reads by a
factor of exactly 1.0, so the fold runs once per policy (k = N) and every
value is the cohorts'. There is no mode: a policy folds alone exactly when a
column the product reads differs by policy.

The basis tables are registered once per process, before any timing. The
result is one JSON object on stdout. Peak RSS is reported by the process for
itself (``ru_maxrss``) and covers everything it did, warm-up included;
``run_matrix.py`` runs each measurement in a fresh process and reads the same
peak from the parent side.

``--engine numpy`` times ``numpy_fast.run`` and ``--engine reference`` times
the per-cell reference ``tests.multistate.dlr_reference.run``, both on the
``simple`` book. ``--agreement`` checks the NumPy baseline against the
per-cell reference on ``--n`` policies and times nothing.
"""

from __future__ import annotations

import argparse
import datetime
import functools
import hashlib
import json
import os
import platform
import random
import resource
import statistics
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, cast

import numpy as np
import polars as pl
import psutil
from loguru import logger

import gaspatchio
from gaspatchio import ActuarialFrame, when
from gaspatchio.assumptions import Table
from gaspatchio.frame.lowering import state_graph_fold
from gaspatchio.multistate import StateGraph

# ``tests.multistate`` holds the synthetic basis and the per-cell reference;
# it imports from ``bindings/python`` whichever way this script is started.
PYTHON_ROOT = Path(__file__).resolve().parents[2]
if str(PYTHON_ROOT) not in sys.path:
    sys.path.insert(0, str(PYTHON_ROOT))

from benchmarks.multistate import numpy_fast  # noqa: E402 -- needs the path above
from tests.multistate import dlr_reference, ip_basis  # noqa: E402 -- as above

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from gaspatchio.column.expression_proxy import ExpressionProxy

VALUATION = datetime.date(2026, 1, 1)
DISCOUNT = ip_basis.ANNUAL_INTEREST
SELECT = ip_basis.SELECT_MONTHS
BOP = "beginning_of_period"
MB = 1024 * 1024
BOOKS = ("simple", "rated")
ENGINES = ("stategraph", "numpy", "reference")
# The columns that fix every rate, pattern and horizon of each book: the
# prototype's basis, counted beside the core's own cohorts.
KEY_COLUMNS = {
    "simple": ["issue_age"],
    "rated": ["issue_age", "incidence_scale", "ctr_scale", "benefit_period_months"],
}
# The prototype's recorded sums (its DLR benchmarks of 2026-10-20): the DLR
# and the benefit outgo over the book, every month, by book and size. A
# regression anchor.
ANCHORS = {
    ("simple", 1_000): (121502199.85245897, 3863314.702595488),
    ("simple", 10_000): (1226498832.2253478, 39138707.40227962),
    ("simple", 100_000): (12212093036.230072, 390284565.15753585),
    ("rated", 1_000): (94264155.81279337, 3989150.1727577867),
    ("rated", 10_000): (914067968.0863456, 39635930.18599348),
    ("rated", 100_000): (9108866120.634687, 396050016.6880579),
}
ANCHOR_TOLERANCE = 1e-12
HORIZON = "num_proj_months"
# The rated book's factors. Claim termination for females is 90% of the basis.
CTR_SCALE = {"M": 1.0, "F": 0.9}
INCIDENCE_SCALE = {"A": 0.8, "B": 1.0, "C": 1.3, "D": 1.8}
# Benefit periods in months; ``None`` pays to expiry.
BENEFIT_PERIODS = (24, 60, None)
# Seeds: the policies are ``ip_basis.model_points(n, seed=BOOK_SEED)``; the
# rated book's sex, occupation and benefit period draw from RATING_SEED.
BOOK_SEED = 7
RATING_SEED = 11
# A month the reference puts at zero must be zero within this.
ZERO = 1e-12


# --- the books ----------------------------------------------------------------------


def book(name: str, n: int, *, per_policy_key: bool = False) -> pl.DataFrame:
    """Return ``n`` active policies of the named book, one row each."""
    policies = ip_basis.model_points(n, seed=BOOK_SEED)
    if name == "simple":
        if per_policy_key:
            policies = policies.with_columns(
                inert_key=pl.col("policy_id").cast(pl.Float64)
            )
        return policies
    rng = random.Random(RATING_SEED)  # noqa: S311 -- reproducible synthetic book
    sex = [rng.choice(tuple(CTR_SCALE)) for _ in range(n)]
    occupation = [rng.choice(tuple(INCIDENCE_SCALE)) for _ in range(n)]
    period = [rng.choice(BENEFIT_PERIODS) for _ in range(n)]
    # To expiry: the benefit runs as long as the cover.
    to_expiry = policies["term_months"].to_list()
    policies = policies.with_columns(
        sex=pl.Series(sex),
        occupation=pl.Series(occupation),
        ctr_scale=pl.Series([CTR_SCALE[s] for s in sex]),
        incidence_scale=pl.Series([INCIDENCE_SCALE[o] for o in occupation]),
        benefit_period_months=pl.Series(
            [t if p is None else p for p, t in zip(period, to_expiry, strict=True)],
            dtype=pl.Int64,
        ),
    )
    if per_policy_key:
        policies = policies.with_columns(inert_key=pl.col("policy_id").cast(pl.Float64))
    return policies


def basis_groups(policies: pl.DataFrame, name: str) -> int:
    """Count the prototype's basis groups: the cohorts its solve folded."""
    return policies.select(KEY_COLUMNS[name]).n_unique()


# --- the basis and the declaration --------------------------------------------------


def register_tables() -> dict[str, Table]:
    """Register the synthetic basis as assumption tables, once per process."""
    act = ip_basis.active_rates()

    def by_age(name: str, value: str) -> Table:
        return Table(
            name=f"bench_dlr_{name}", source=act, dimensions={"age": "age"}, value=value
        )

    return {
        "ix": by_age("ix", "ix_m"),
        "wx": by_age("wx", "wx_m"),
        "qx": by_age("qx", "qx_m"),
        "select": Table(
            name="bench_dlr_ctr_select",
            source=ip_basis.ctr_select(),
            dimensions={"age_at_claim": "age_at_claim", "claim_month": "claim_month"},
            value="ctr",
        ),
        "ultimate": Table(
            name="bench_dlr_ctr_ultimate",
            source=ip_basis.ctr_ultimate(),
            dimensions={"age": "age"},
            value="ctr",
        ),
    }


def projected(policies: pl.DataFrame) -> ActuarialFrame:
    """Project the policies monthly to age 65, with attained age by month."""
    af = ActuarialFrame(policies)
    af = af.projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    af.attained_age = af.issue_age + af.month // 12
    return af


def declare(
    af: ActuarialFrame,
    tables: Mapping[str, Table],
    *,
    rated: bool,
    ultimate_after: int | None,
    per_policy_key: bool,
) -> StateGraph:
    """Declare income protection on the book's frame, as the gates declare it."""
    g = StateGraph("ip", states=["active", "disabled", "lapsed", "dead", "off_claim"])
    g.clock("disabled", ultimate_after=ultimate_after)

    on_claim = g.time_in("disabled")
    age_at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    # Clip the select key: `when` evaluates the select branch on every cell.
    select = tables["select"].lookup(
        age_at_claim=age_at_claim, claim_month=on_claim.clip(0, SELECT - 1)
    )
    ctr: pl.Expr | ExpressionProxy = (
        when(on_claim < SELECT)
        .then(select)
        .otherwise(tables["ultimate"].lookup(age=af.attained_age))
    )
    incidence: pl.Expr | ExpressionProxy = tables["ix"].lookup(age=af.attained_age)
    if rated:
        incidence = incidence * af.incidence_scale
        # The clocked rate first, as in any arithmetic with a frame column.
        ctr = ctr * af.ctr_scale
    if per_policy_key:
        incidence = incidence * (1.0 + 0.0 * af.inert_key)

    g.probability("active", "disabled", incidence)
    g.probability("active", "lapsed", tables["wx"].lookup(age=af.attained_age))
    g.probability("active", "dead", tables["qx"].lookup(age=af.attained_age))
    g.probability("disabled", "off_claim", ctr)
    g.pays(
        af.monthly_benefit,
        while_in="disabled",
        timing=BOP,
        name="benefit",
        pattern=(
            when(on_claim < af.benefit_period_months).then(1.0).otherwise(0.0)
            if rated
            else None
        ),
    )
    return g


# --- timing the fold's phases --------------------------------------------------------

# The fold's own steps on the core, by the name each is timed under: the plan
# built at the assignments, each run of the fold's step inside af.collect()
# (the rates on the cells, the pool's check and the kernel, per cohort), and
# each slice folded within it. Slices nest inside the run; the rest of the
# collect is Polars: the frame, the grouping, the join back.
PHASES = {
    (state_graph_fold, "_build"): "build",
    (state_graph_fold._Fold, "run"): "fold",  # noqa: SLF001 -- timed, not called
    (state_graph_fold._Fold, "_fold"): "slices",  # noqa: SLF001
}


@dataclass(slots=True)
class PhaseClock:
    """Seconds inside each of the fold's steps, and the cohorts each run folded."""

    seconds: dict[str, float] = field(default_factory=dict)
    cohorts: list[pl.DataFrame] = field(default_factory=list)

    def install(self, names: Mapping[tuple[object, str], str]) -> None:
        """Wrap each named function of its owner so its time is added up."""
        for (owner, name), label in names.items():
            setattr(owner, name, self._timed(getattr(owner, name), label))

    def _timed(
        self, original: Callable[..., object], label: str
    ) -> Callable[..., object]:
        @functools.wraps(original)
        def timed(*args: object, **kwargs: object) -> object:
            if label == "fold":
                self.cohorts.append(cast("pl.DataFrame", args[1]))
            started = time.perf_counter()
            try:
                return original(*args, **kwargs)
            finally:
                elapsed = time.perf_counter() - started
                self.seconds[label] = self.seconds.get(label, 0.0) + elapsed

        return timed

    def take(self) -> tuple[dict[str, float], list[pl.DataFrame]]:
        """Return the seconds per step and the cohorts folded; start again from zero."""
        taken = {label: self.seconds.get(label, 0.0) for label in PHASES.values()}
        cohorts = list(self.cohorts)
        self.seconds.clear()
        self.cohorts.clear()
        return taken, cohorts


# --- one run -------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Spec:
    """One measurement: the book, its size, the clock and the per-policy key."""

    engine: str
    book: str
    n: int
    grid: int | None
    per_policy_key: bool
    repeat: int


@dataclass(slots=True)
class ModelRun:
    """One run of the model: total and per-step seconds, and what it computed."""

    total: float
    assign_dlr: float
    assign_benefit: float
    collect: float
    phases: dict[str, float]
    dlr_sum: float
    benefit_sum: float
    k: int
    horizons: list[int]


def run_model(
    spec: Spec,
    policies: pl.DataFrame,
    tables: Mapping[str, Table],
    clock: PhaseClock,
) -> ModelRun:
    """Build the frame and the graph, assign both outputs and collect the frame."""
    clock.take()
    started = time.perf_counter()
    af = projected(policies)
    g = declare(
        af,
        tables,
        rated=spec.book == "rated",
        ultimate_after=spec.grid,
        per_policy_key=spec.per_policy_key,
    )
    dlr_started = time.perf_counter()
    af.dlr = g.held_reserve(af, state="disabled", discount=DISCOUNT)
    benefit_started = time.perf_counter()
    af.benefit_outgo = g.cashflow(af, "benefit")
    collect_started = time.perf_counter()
    out = af.collect()
    finished = time.perf_counter()
    phases, cohorts = clock.take()
    sums = out.select(
        pl.col("dlr").list.sum().sum(), pl.col("benefit_outgo").list.sum().sum()
    ).row(0)
    return ModelRun(
        total=finished - started,
        assign_dlr=benefit_started - dlr_started,
        assign_benefit=collect_started - benefit_started,
        collect=finished - collect_started,
        phases=phases,
        dlr_sum=float(sums[0]),
        benefit_sum=float(sums[1]),
        k=sum(frame.height for frame in cohorts),
        horizons=[
            int(count) - 1
            for frame in cohorts
            for count in frame.get_column(HORIZON).to_list()
        ],
    )


def run_fixed_cost(policies: pl.DataFrame) -> float:
    """Time the frame and its projection collected with no model on it."""
    started = time.perf_counter()
    af = ActuarialFrame(policies)
    af = af.projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    af.collect()
    return time.perf_counter() - started


def rss_mb() -> float:
    """Return this process's resident memory now, in MB."""
    return float(psutil.Process().memory_info().rss) / MB


def peak_rss_mb() -> float:
    """Return this process's peak resident memory so far, in MB."""
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # macOS reports bytes, Linux kilobytes.
    return peak / MB if sys.platform == "darwin" else peak / 1024


def mark(progress: Path | None, what: str) -> None:
    """Note a finished run in the progress file the parent watches, if any."""
    if progress is not None:
        with progress.open("a") as f:
            f.write(f"{time.time():.1f} {what}\n")


def summary(seconds: Sequence[float]) -> dict[str, float | list[float]]:
    """Return the runs' seconds with their median and minimum."""
    return {
        "runs": list(seconds),
        "median": statistics.median(seconds),
        "min": min(seconds),
    }


def grid_cells(horizons: Sequence[int], spec: Spec) -> dict[str, int]:
    """Count the months-in-state cells the fold laid for 'disabled', per cohort.

    Each cohort of horizon ``T`` lays ``T(T+1)/2`` cells on the full grid and
    ``T(K+1)`` pooled at ``K`` -- or the full grid where no life reaches the
    rung, ``K >= T - 1`` -- and a pool the tree cannot prove is checked on the
    ``tail(tail+1)/2`` cells past it, ``tail = T - 1 - K``.
    """
    t = np.asarray(horizons, dtype=np.int64)
    if spec.grid is None:
        folded = t * (t + 1) // 2
        checked = np.zeros_like(t)
    else:
        pooled = spec.grid < t - 1
        folded = np.where(pooled, t * (spec.grid + 1), t * (t + 1) // 2)
        tail = np.maximum(t - 1 - spec.grid, 0)
        checked = tail * (tail + 1) // 2
    return {
        "rows_solved": int(t.size),
        "folded": int(folded.sum()),
        "checked": int(checked.sum()),
    }


def anchor_gaps(spec: Spec, run: ModelRun) -> dict[str, float] | None:
    """Return each sum's relative gap from the prototype's recorded one, or None.

    Raises:
        SystemExit: If a sum moved past ``ANCHOR_TOLERANCE``: the reserve the
            benchmark times is not the reserve the prototype timed.
    """
    anchor = ANCHORS.get((spec.book, spec.n))
    if anchor is None:
        return None
    dlr, benefit = anchor
    gaps = {
        "dlr": abs(run.dlr_sum - dlr) / dlr,
        "benefit": abs(run.benefit_sum - benefit) / benefit,
    }
    if max(gaps.values()) > ANCHOR_TOLERANCE:
        msg = (
            f"the {spec.book} book of {spec.n:,} policies sums to DLR {run.dlr_sum!r} "
            f"and benefit outgo {run.benefit_sum!r}, against the prototype's {dlr!r} "
            f"and {benefit!r}: relative gaps {gaps}"
        )
        raise SystemExit(msg)
    return gaps


def measure_stategraph(spec: Spec, progress: Path | None) -> dict[str, object]:
    """Time the StateGraph model and the fixed cost beside it."""
    policies = book(spec.book, spec.n, per_policy_key=spec.per_policy_key)
    tables = register_tables()
    clock = PhaseClock()
    clock.install(PHASES)
    rss = {"base": rss_mb()}

    run_fixed_cost(policies)
    fixed = [run_fixed_cost(policies) for _ in range(spec.repeat)]
    rss["after_fixed_cost"] = rss_mb()
    mark(progress, "fixed cost")

    run_model(spec, policies, tables, clock)
    rss["after_warm_up"] = rss_mb()
    # The peak through the first model run: what one valuation run needs.
    rss["peak_through_warm_up"] = peak_rss_mb()
    mark(progress, "warm-up")
    runs = []
    after_run = []
    for r in range(spec.repeat):
        runs.append(run_model(spec, policies, tables, clock))
        after_run.append(rss_mb())
        mark(progress, f"run {r + 1}")

    return {
        "k": runs[-1].k,
        "basis_groups": basis_groups(policies, spec.book),
        "policy_months": int((policies["term_months"] + 1).sum()),
        "cells_per_clocked_read": grid_cells(runs[-1].horizons, spec),
        "fixed_cost_s": summary(fixed),
        "model_s": summary([x.total for x in runs]),
        "assign_dlr_s": summary([x.assign_dlr for x in runs]),
        "assign_benefit_s": summary([x.assign_benefit for x in runs]),
        "collect_s": summary([x.collect for x in runs]),
        "phases_s": {
            label: summary([x.phases[label] for x in runs]) for label in PHASES.values()
        },
        "rss_mb": rss | {"after_run": after_run},
        "dlr_sum": runs[-1].dlr_sum,
        "benefit_sum": runs[-1].benefit_sum,
        "anchor_gaps": anchor_gaps(spec, runs[-1]),
    }


def measure_loop(spec: Spec, progress: Path | None) -> dict[str, object]:
    """Time a per-policy loop: the NumPy baseline or the per-cell reference."""
    policies = book("simple", spec.n)
    engine = numpy_fast.run if spec.engine == "numpy" else dlr_reference.run
    rss = {"base": rss_mb()}
    engine(policies)
    rss["after_warm_up"] = rss_mb()
    rss["peak_through_warm_up"] = peak_rss_mb()
    mark(progress, "warm-up")
    seconds = []
    out: dict[int, dict[str, np.ndarray]] = {}
    for r in range(spec.repeat):
        started = time.perf_counter()
        out = engine(policies)
        seconds.append(time.perf_counter() - started)
        mark(progress, f"run {r + 1}")
    return {
        "k": spec.n,
        "policy_months": int((policies["term_months"] + 1).sum()),
        "model_s": summary(seconds),
        "rss_mb": rss,
        "dlr_sum": float(sum(x["dlr"].sum() for x in out.values())),
        "benefit_sum": float(sum(x["benefit_outgo"].sum() for x in out.values())),
    }


# --- the NumPy baseline against the per-cell reference ------------------------------


def relative_gap(got: np.ndarray, want: np.ndarray) -> float:
    """Return the largest relative difference over the months of one output."""
    if got.shape != want.shape:
        return float("inf")
    scale = np.abs(want)
    gap = np.abs(got - want)
    zero = scale == 0
    if (gap[zero] > ZERO).any():
        return float("inf")
    return float((gap[~zero] / scale[~zero]).max(initial=0.0))


def agreement(n: int) -> dict[str, object]:
    """Compare the NumPy baseline with the per-cell reference, output by output."""
    policies = book("simple", n)
    fast = numpy_fast.run(policies)
    reference = dlr_reference.run(policies)
    columns = ("active", "on_claim", "benefit_outgo", "dlr")
    worst = {
        column: max(
            relative_gap(fast[pid][column], reference[pid][column]) for pid in reference
        )
        for column in columns
    }
    return {
        "policies": n,
        "issue_ages": sorted(set(policies["issue_age"])),
        "max_relative_gap": worst,
    }


# --- the environment -----------------------------------------------------------------


def command(*args: str) -> str:
    """Run a command and return its output, stripped."""
    done = subprocess.run(args, capture_output=True, text=True, check=True)  # noqa: S603
    return done.stdout.strip()


def machine() -> tuple[str, float, int]:
    """Return the CPU model, the memory in GB and the logical CPUs, macOS or Linux."""
    if sys.platform == "darwin":
        brand, memsize, ncpu = command(
            "sysctl", "-n", "machdep.cpu.brand_string", "hw.memsize", "hw.ncpu"
        ).splitlines()
        return brand, int(memsize) / 1024**3, int(ncpu)
    models = [
        line.split(":", 1)[1].strip()
        for line in Path("/proc/cpuinfo").read_text().splitlines()
        if line.startswith("model name") and ":" in line
    ]
    (total,) = (
        line
        for line in Path("/proc/meminfo").read_text().splitlines()
        if line.startswith("MemTotal:")
    )
    kilobytes = int(total.split()[1])
    cpu = models[0] if models else platform.processor()
    return cpu, kilobytes / 1024**2, os.cpu_count() or 0


def environment() -> dict[str, object]:
    """Record the build, the code and the machine a measurement ran on."""
    package = Path(gaspatchio.__file__).parent
    (library,) = package.glob("_internal*.so")
    with library.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    dirty = command("git", "-C", str(PYTHON_ROOT), "status", "--porcelain")
    cpu, memory_gb, logical_cpus = machine()
    return {
        "so": library.name,
        "so_sha256": digest,
        "git_sha": command("git", "-C", str(PYTHON_ROOT), "rev-parse", "HEAD"),
        "git_dirty": bool(dirty),
        "cpu": cpu,
        "memory_gb": memory_gb,
        "logical_cpus": logical_cpus,
        "os": platform.platform(),
        "python": platform.python_version(),
        "polars": pl.__version__,
        "numpy": np.__version__,
    }


# --- the command line ----------------------------------------------------------------


def grid_value(text: str) -> int | None:
    """Parse ``--grid``: ``full`` or the month ``K`` the clock pools from."""
    if text == "full":
        return None
    k = int(text)
    if k < 1:
        msg = f"--grid is 'full' or a whole number of months, 1 or more; got {text}"
        raise argparse.ArgumentTypeError(msg)
    return k


def parse(argv: Sequence[str] | None) -> argparse.Namespace:
    """Read the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--n", type=int, required=True, help="policies in the book")
    parser.add_argument("--grid", type=grid_value, default=None, help="full or K")
    parser.add_argument(
        "--per-policy-key", action="store_true", help="fold every policy alone (k = N)"
    )
    parser.add_argument("--book", choices=BOOKS, default="simple")
    parser.add_argument("--repeat", type=int, default=3, help="timed runs")
    parser.add_argument("--engine", choices=ENGINES, default="stategraph")
    parser.add_argument(
        "--agreement",
        action="store_true",
        help="check the NumPy baseline against the per-cell reference; time nothing",
    )
    parser.add_argument(
        "--progress", type=Path, default=None, help="file to note each finished run"
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    """Run one measurement and write it to stdout as one JSON object."""
    args = parse(argv)
    logger.remove()
    logger.add(sys.stderr, level="WARNING")
    logger.enable("gaspatchio")
    if args.agreement:
        sys.stdout.write(json.dumps(agreement(args.n)) + "\n")
        return
    spec = Spec(
        engine=args.engine,
        book=args.book if args.engine == "stategraph" else "simple",
        n=args.n,
        grid=args.grid,
        per_policy_key=args.per_policy_key,
        repeat=args.repeat,
    )
    measure = measure_stategraph if spec.engine == "stategraph" else measure_loop
    # Recorded first, so its subprocesses and file read come before the timing.
    machine = environment()
    load_before = os.getloadavg()
    result = {
        "engine": spec.engine,
        "book": spec.book,
        "n": spec.n,
        "grid": "full" if spec.grid is None else spec.grid,
        "mode": ("per_policy_key" if spec.per_policy_key else "cohort")
        if spec.engine == "stategraph"
        else None,
        "repeat": spec.repeat,
        **measure(spec, args.progress),
        "peak_rss_mb_self": peak_rss_mb(),
        # The machine's 1-, 5- and 15-minute load averages, before and after:
        # other work on the machine shows here.
        "load_average": {"before": load_before, "after": os.getloadavg()},
        "environment": machine,
    }
    sys.stdout.write(json.dumps(result) + "\n")


if __name__ == "__main__":
    main()
