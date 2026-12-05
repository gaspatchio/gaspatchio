# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A state-graph reserve on whatever device JAX has: time, memory, agreement.

One matrix, the same on a CPU and on a card: the disabled life reserve of slice
four's books (``bindings/python/benchmarks/multistate/bench_dlr.py``), exported
to an executable artifact and folded by this engine. The simple book (36 issue
ages) pooled from 24 months, the rated book (up to 856 cohorts) pooled from 60,
each at 1,000, 10,000 and 100,000 policies; and the full-grid product, the
ceiling, at 1,000 and 10,000 only.

**A row, measured separately, each in a process of its own**, so a peak memory
is that process's and a compiler is paid for where it is named:

* the **cold compile** of every program the run builds, in a fresh process over
  an empty ``JAX_COMPILATION_CACHE_DIR``, and the **cached compile** of the same
  programs in a second fresh process over what the first left;
* the **warm batch**, the median of five runs of one compiled batch, each
  ending in ``block_until_ready`` on every output, and the whole **region pass**
  (every batch run and read back, nothing published);
* the **wall through ``gspio audit run``**, in a fresh process;
* **Polars beside it**, in the same session through the core's own venv: the
  wall of ``gspio run`` on the same model and book, and the reserve bench's
  own fold phases, which is what gives Polars a cost per cohort.

**The agreement** is taken at 1,000 policies on the same device: every
value-bearing node against a fresh ``gspio run --every-node``, the worst
ratio under the agreement rule, and the count of cells JAX publishes as -0.0
where Polars holds +0.0. A card has no bit-for-bit claim, but it may publish no
negative zero either; the count is the check.

**What is recorded and what is not.** It asserts no time: figures are measured,
written and read by a person. Every row is a row whatever became of it --
measured, or not reached with the reason, or a step that failed with what it
said -- and the JSON and the Markdown are both rewritten after every row, so a
run killed part way keeps what it finished. A second run with ``--rows`` over
an existing report replaces those rows and keeps the others.

**Nothing here is one machine's.** Every path is relative to this checkout or
an argument, and the device is whatever JAX reports. The core's venv
(``bindings/python/.venv``) must carry the same wheel as this engine's.

Usage, from ``engines/jax``::

    .venv/bin/python -m bench.state_graph_probe --report ../../ref/32-benchmarks/results
    .venv/bin/python -m bench.state_graph_probe --report out --rows simple:24:1000
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import platform
import resource
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Final

PROJECT = Path(__file__).resolve().parents[1]
CHECKOUT = PROJECT.parents[1]
CORE = CHECKOUT / "bindings/python"
BENCH_DLR = CORE / "benchmarks/multistate/bench_dlr.py"

# The matrix: book, the month the clock pools from (None for the full grid),
# and the sizes. The rated book pools from 60 because its 60-month benefit
# period reads the months on claim past 24, so 60 is the earliest exact rung.
SIZES: Final = (1_000, 10_000, 100_000)
CEILING_SIZES: Final = (1_000, 10_000)
MATRIX: Final[tuple[tuple[str, int | None, tuple[int, ...]], ...]] = (
    ("simple", 24, SIZES),
    ("rated", 60, SIZES),
    ("simple", None, CEILING_SIZES),
)
AGREEMENT_AT: Final = 1_000
WARM_RUNS: Final = 5
BAND: Final = 1e-12
# One process may take this long before it is recorded as not reached.
ROW_TIMEOUT_S: Final = 1_800
# The README's arithmetic: bytes one dense history holds, per policy, at this
# many periods on the full grid.
README_T: Final = 480
BYTES_PER_MB: Final = 1024**2
# How far a measured multiple of N/k may stand from 1 and still be "about" it.
FACTOR: Final = 2.0

_MODEL = '''\
"""The disabled life reserve of the state-graph benchmark, for the artifact door."""

from __future__ import annotations

import importlib.util
import sys

from gaspatchio import ActuarialFrame

# Loaded by its file, after the package, so the checkout's own source tree never
# stands ahead of the installed core.
_SPEC = importlib.util.spec_from_file_location("bench_dlr", {bench_dlr!r})
bench_dlr = importlib.util.module_from_spec(_SPEC)
sys.modules["bench_dlr"] = bench_dlr
_SPEC.loader.exec_module(bench_dlr)


def main(af: ActuarialFrame) -> ActuarialFrame:
    """Project the book and read the reserve and the benefit outgo."""
    tables = bench_dlr.register_tables()
    af = af.projection.set(
        valuation_date=bench_dlr.VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    af.attained_age = af.issue_age + af.month // 12
    g = bench_dlr.declare(
        af,
        tables,
        rated={rated!r},
        ultimate_after={ultimate_after!r},
        per_policy_key=False,
    )
    af.dlr = g.held_reserve(af, state="disabled", discount=bench_dlr.DISCOUNT)
    af.benefit_outgo = g.cashflow(af, "benefit")
    return af
'''

# Run with -P, so the working directory is not on the path. The package is
# imported first for the same reason the model imports it first.
_CORE_EXTENSION = """\
from gaspatchio import _internal
print(_internal.__file__)
"""

_MAKE_BOOK = """\
import importlib.util, json, sys
import gaspatchio
path, name, n, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
spec = importlib.util.spec_from_file_location("bench_dlr", path)
bench_dlr = importlib.util.module_from_spec(spec)
sys.modules["bench_dlr"] = bench_dlr
spec.loader.exec_module(bench_dlr)
book = bench_dlr.book(name, n)
book.write_parquet(out)
print(json.dumps({
    "cohorts": bench_dlr.basis_groups(book, name),
    "policy_months": int((book["term_months"] + 1).sum()),
}))
"""


def _peak_rss_mb() -> float:
    """Return this process's peak resident set, in megabytes, on either platform."""
    peak = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    return peak / BYTES_PER_MB if platform.system() == "Darwin" else peak / 1024


def _device_peak_mb() -> float | None:
    """Return the device's peak bytes in use, in megabytes, where it reports one."""
    import jax

    stats = jax.devices()[0].memory_stats()
    if not stats or "peak_bytes_in_use" not in stats:
        return None
    return float(stats["peak_bytes_in_use"]) / BYTES_PER_MB


# --- the children ------------------------------------------------------------------
#
# Every measurement below runs in an interpreter of its own and prints one JSON
# object as its last line beginning with "{". JAX is imported only here, so the
# parent holds no device and its memory is nobody's measurement.


def _loaded(artifact: str, book: str) -> tuple[Any, Any, Any]:
    """Return the plan, the prepared book and the book as a frame."""
    import polars as pl

    import gaspatchio_jax  # noqa: F401 -- turns x64 on and configures the cache
    from gaspatchio_jax.plan import ExecutionPlan

    document = json.loads(Path(artifact).read_text(encoding="utf-8"))
    frame = pl.read_parquet(book)
    plan = ExecutionPlan.stage_inspect(document)
    return plan, plan.stage_prepare(plan.stage_validate_inputs(frame)), frame


def _compile_pass(artifact: str, book: str, grid: int | None) -> dict[str, Any]:
    """Build every program the run would, compute nothing, and say what they cost."""
    from gaspatchio_jax.batching import BUDGET_BYTES, bytes_per_policy, chunks, grouped
    from gaspatchio_jax.plan import ExecutionPlan
    from gaspatchio_jax.state_graph_fold import width_of

    plan, prepared, _ = _loaded(artifact, book)
    outcomes: list[Any] = []
    running = ExecutionPlan.compile_for

    def counted(self: Any, *arguments: Any, **named: Any) -> Any:  # noqa: ANN401 -- passed through
        built = running(self, *arguments, **named)
        outcomes.append(built[1])
        return built

    ExecutionPlan.compile_for = counted  # type: ignore[method-assign]
    started = time.perf_counter()
    groups: list[dict[str, Any]] = []
    for group in grouped(prepared.widths, prepared.inputs.rows):
        size, per_policy = plan._batch_for(prepared, group, BUDGET_BYTES)  # noqa: SLF001
        pieces = list(chunks(group, size))
        program = None
        for rows in (pieces[0], pieces[-1]):
            settled = plan.stage_settle(prepared, rows)
            program, _ = plan._program_for(settled)  # noqa: SLF001
        if program is None:
            continue
        settled = plan.stage_settle(prepared, pieces[0])
        program, _ = plan._program_for(settled)  # noqa: SLF001
        bucket = max(program.buckets)
        width = width_of(grid, bucket=bucket, clocked=True)
        groups.append(
            {
                "bucket": bucket,
                "group_policies": int(group.size),
                "batch_policies": int(size),
                "batches": len(pieces),
                "bytes_per_policy": bytes_per_policy(program.compiled, settled.count),
                "bytes_per_policy_sized": per_policy,
                "width": width,
                "cells_per_row": (bucket + 1) * width,
                "one_history_mb": (bucket + 1) * width * 8 / BYTES_PER_MB,
            }
        )
    wall = time.perf_counter() - started
    compiled = [one for one in outcomes if not one.persistent]
    loaded = [one for one in outcomes if one.persistent]
    return {
        "programs_compiled": len(plan.programs),
        "seconds_compiling": round(sum(o.compile_seconds for o in compiled), 3),
        "seconds_loading": round(sum(o.compile_seconds for o in loaded), 3),
        "seconds_in_programs": round(sum(o.compile_seconds for o in outcomes), 3),
        "from_compiler": len(compiled),
        "from_persistent_cache": len(loaded),
        "pass_s": round(wall, 3),
        "groups": groups,
        "peak_rss_mb": round(_peak_rss_mb(), 1),
        "device_peak_mb": _device_peak_mb(),
    }


def _warm_pass(artifact: str, book: str) -> dict[str, Any]:
    """Time one warm batch five times, then the region pass over the whole book."""
    import jax
    import numpy as np

    from gaspatchio_jax.batching import BUDGET_BYTES, chunks, grouped
    from gaspatchio_jax.plan import ExecutionPlan, _axes_in

    plan, prepared, _ = _loaded(artifact, book)
    all_groups = grouped(prepared.widths, prepared.inputs.rows)

    def longest(group: Any) -> int:  # noqa: ANN401 -- an index array
        return max(int(np.max(prepared.widths[key][group])) for key in prepared.widths)

    group = max(all_groups, key=longest)
    size, _ = plan._batch_for(prepared, group, BUDGET_BYTES)  # noqa: SLF001
    settled = plan.stage_settle(prepared, next(iter(chunks(group, size))))
    program, _ = plan._program_for(settled)  # noqa: SLF001
    arrays = tuple(settled.values[name].array for name in program.names)
    counts = tuple(axis.t for axis in _axes_in(settled.values))
    runs: list[float] = []
    for _run in range(WARM_RUNS):
        started = time.perf_counter()
        jax.block_until_ready(program.compiled(arrays, counts))
        runs.append(time.perf_counter() - started)
    del arrays, counts, settled
    outcomes: list[Any] = []
    running = ExecutionPlan.compile_for

    def counted(self: Any, *arguments: Any, **named: Any) -> Any:  # noqa: ANN401 -- passed through
        built = running(self, *arguments, **named)
        outcomes.append(built[1])
        return built

    ExecutionPlan.compile_for = counted  # type: ignore[method-assign]
    started = time.perf_counter()
    batches = 0
    for batched in plan.stage_batches(prepared):
        batches += 1
        del batched
    region = time.perf_counter() - started
    loading = sum(one.compile_seconds for one in outcomes)
    return {
        "warm_median_s": round(statistics.median(runs), 6),
        "warm_runs_s": [round(one, 6) for one in runs],
        "warm_batch_policies": int(next(iter(chunks(group, size))).size),
        "warm_bucket": max(program.buckets),
        "region_s": round(region, 3),
        "region_loading_s": round(loading, 3),
        "region_net_s": round(region - loading, 3),
        "region_batches": batches,
        "peak_rss_mb": round(_peak_rss_mb(), 1),
        "device_peak_mb": _device_peak_mb(),
    }


def _wall_pass(artifact: str, book: str, out: str) -> dict[str, Any]:
    """Run the book through the ``audit run`` command, in this process."""
    from gaspatchio.cli import app

    answered = app(
        ["audit", "run", artifact, book, "--engine", "jax", "-o", out],
        standalone_mode=False,
    )
    if answered not in (None, 0):
        message = f"audit run answered {answered!r}"
        raise RuntimeError(message)
    return {
        "peak_rss_mb": round(_peak_rss_mb(), 1),
        "device_peak_mb": _device_peak_mb(),
    }


def _negative_zeros(reference: Any, answered: Any) -> dict[str, int]:  # noqa: ANN401 -- two frames
    """Count the cells JAX holds as -0.0 where Polars holds +0.0, column by column."""
    import numpy as np

    found: dict[str, int] = {}
    for name in sorted(set(reference.columns) & set(answered.columns)):
        left, right = reference[name], answered[name]
        if left.dtype.is_nested():
            left, right = left.explode(), right.explode()
        if not left.dtype.is_float() or not right.dtype.is_float():
            continue
        polars_side, jax_side = left.to_numpy(), right.to_numpy()
        if polars_side.size != jax_side.size:
            continue
        bad = (
            (jax_side == 0.0)
            & np.signbit(jax_side)
            & (polars_side == 0.0)
            & ~np.signbit(polars_side)
        )
        count = int(np.count_nonzero(bad))
        if count:
            found[name] = count
    return found


def _agreement_pass(artifact: str, book: str, reference: str) -> dict[str, Any]:
    """Run every node on this device and compare it with Polars' every-node file."""
    import polars as pl

    import gaspatchio_jax  # noqa: F401 -- turns x64 on before the engine reads it
    from gaspatchio.engines import engine_named
    from gaspatchio.engines.compare import compare_results
    from gaspatchio.engines.protocol import FrameSink, read_manifest

    document = json.loads(Path(artifact).read_text(encoding="utf-8"))
    frame = pl.read_parquet(book)
    answered = engine_named("jax").run(document, frame, FrameSink(), every_node=True)
    polars = pl.read_parquet(reference)
    report = compare_results(
        document,
        polars,
        answered.columns,
        before_manifest=read_manifest(Path(reference)),
        after_manifest=answered.manifest,
    )
    measured = [line for line in report.lines if line.max_ratio is not None]
    at = max(measured, key=lambda line: line.max_ratio or 0.0, default=None)
    worst = 0.0 if at is None else (at.max_ratio or 0.0)
    zeros = _negative_zeros(polars, answered.columns)
    return {
        "policies": frame.height,
        "lines": len(report.lines),
        "worst_ratio": worst,
        "worst_node": None if at is None else at.node_id,
        "verdict": report.verdict,
        "missing": list(report.missing),
        "same_inputs": bool(report.same_inputs),
        "disagreeing": [
            line.node_id for line in report.lines if line.verdict != "agree"
        ],
        "band": BAND,
        "negative_zeros": sum(zeros.values()),
        "negative_zeros_by_column": zeros,
        "device_peak_mb": _device_peak_mb(),
    }


def _sha256_16(path: Path) -> str:
    """Return the first sixteen hex digits of a file's sha256."""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def _environment_pass() -> dict[str, Any]:
    """Return what this interpreter is running on, once the engine is loaded."""
    import jax
    import jaxlib
    import polars as pl

    import gaspatchio_jax  # noqa: F401 -- turns x64 on before it is read back
    from gaspatchio import _internal

    return {
        "backend": jax.default_backend(),
        "device_kinds": [one.device_kind for one in jax.devices()],
        "x64": bool(jax.config.read("jax_enable_x64")),
        "jax": jax.__version__,
        "jaxlib": jaxlib.__version__,
        "polars": pl.__version__,
        "python": platform.python_version(),
        "extension_sha256_16": _sha256_16(Path(_internal.__file__)),
    }


def _child(argv: argparse.Namespace) -> int:
    """Run one measurement in this process and print its one JSON object."""
    from loguru import logger

    logger.remove()
    if argv.child == "compile":
        measured = _compile_pass(argv.artifact, argv.book, argv.grid_value)
    elif argv.child == "warm":
        measured = _warm_pass(argv.artifact, argv.book)
    elif argv.child == "wall":
        measured = _wall_pass(argv.artifact, argv.book, argv.out)
    elif argv.child == "agreement":
        measured = _agreement_pass(argv.artifact, argv.book, argv.reference)
    else:
        measured = _environment_pass()
    print(json.dumps(measured))  # noqa: T201 -- the parent reads it
    return 0


# --- the parent --------------------------------------------------------------------


def _cpu_model() -> str:
    """Return the CPU's model name, as far as this platform says."""
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        for line in cpuinfo.read_text(encoding="utf-8").splitlines():
            if line.startswith("model name") and ":" in line:
                return line.split(":", 1)[1].strip()
    return platform.processor()


def _git(*arguments: str) -> str:
    """Return one git answer about this checkout, stripped."""
    done = subprocess.run(  # noqa: S603 -- git, in this checkout
        ["git", "-C", str(CHECKOUT), *arguments],  # noqa: S607 -- git from PATH
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


def _run(
    command: list[str],
    *,
    cwd: Path,
    timeout_s: float,
    environment: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Run a process to its end; return its wall, its own peak and what it said."""
    with tempfile.TemporaryFile("w+") as out, tempfile.TemporaryFile("w+") as err:
        started = time.perf_counter()
        process = subprocess.Popen(  # noqa: S603 -- our own venvs and this module
            command,
            stdout=out,
            stderr=err,
            cwd=cwd,
            env=None if environment is None else {**os.environ, **environment},
        )
        status, usage, timed_out = None, None, False
        while status is None:
            pid, waited, used = os.wait4(process.pid, os.WNOHANG)
            if pid == process.pid:
                status, usage = waited, used
            elif time.perf_counter() - started > timeout_s:
                process.kill()
                timed_out = True
                _, status, usage = os.wait4(process.pid, 0)
            else:
                time.sleep(0.05)
        process.returncode = os.waitstatus_to_exitcode(status)
        seconds = time.perf_counter() - started
        out.seek(0)
        err.seek(0)
        stdout, stderr = out.read(), err.read()
    peak = float(usage.ru_maxrss)
    return {
        "returncode": process.returncode,
        "timed_out": timed_out,
        "seconds": round(seconds, 3),
        "peak_rss_mb": round(
            peak / BYTES_PER_MB if platform.system() == "Darwin" else peak / 1024, 1
        ),
        "stdout": stdout,
        "stderr": stderr,
    }


def _in_a_child(
    mode: str, arguments: list[str], cache: Path | None, timeout_s: float
) -> dict[str, Any]:
    """Run one child of this module; return its JSON, or what stopped it, as a dict."""
    environment = {} if cache is None else {"JAX_COMPILATION_CACHE_DIR": str(cache)}
    done = _run(
        [
            sys.executable,
            "-m",
            "bench.state_graph_probe",
            "--child",
            mode,
            *arguments,
        ],
        cwd=PROJECT,
        timeout_s=timeout_s,
        environment=environment,
    )
    lines = [line for line in done["stdout"].splitlines() if line.startswith("{")]
    outcome = {"process_s": done["seconds"], "process_peak_rss_mb": done["peak_rss_mb"]}
    if done["returncode"] == 0 and lines:
        read: dict[str, Any] = json.loads(lines[-1])
        return {"outcome": "measured", **read, **outcome}
    return {**outcome, **_failure(done, timeout_s)}


def _failure(done: dict[str, Any], timeout_s: float) -> dict[str, Any]:
    """Return what became of a process that did not finish its measurement."""
    tail = done["stderr"][-1500:]
    if done["timed_out"]:
        return {"outcome": "not-reached", "reason": f"no answer within {timeout_s:g} s"}
    if done["returncode"] < 0 or "resource_exhausted" in tail.lower():
        return {
            "outcome": "out-of-memory",
            "error": f"exit {done['returncode']}: {tail}",
        }
    return {"outcome": "failed", "error": f"exit {done['returncode']}: {tail}"}


def _core_tool(command: list[str], core_venv: Path, timeout_s: float) -> dict[str, Any]:
    """Run one tool of the core's own venv, from a directory that shadows nothing.

    Never from the checkout and never with it on ``PYTHONPATH``: on a wheel
    install the source tree's ``gaspatchio`` has no extension in it, and standing
    ahead of site-packages it would fail every import.
    """
    return _run(command, cwd=core_venv, timeout_s=timeout_s) | {
        "tool": Path(command[0]).relative_to(core_venv).as_posix()
    }


def _grid_label(grid: int | None) -> str:
    """Return how a clock's grid is named in a report."""
    return "full" if grid is None else str(grid)


def _row_key(book: str, grid: int | None, policies: int) -> str:
    """Return the name a row goes by."""
    return f"{book}:{_grid_label(grid)}:{policies}"


def _parsed_row(text: str) -> tuple[str, int | None, int]:
    """Read one ``book:grid:policies`` spelling back into a row."""
    book, grid, policies = text.split(":")
    return book, None if grid == "full" else int(grid), int(policies)


def _prepared_inputs(
    book: str,
    grid: int | None,
    policies: int,
    *,
    work: Path,
    core_venv: Path,
) -> dict[str, Any]:
    """Write the row's book, model and artifact, through the core's own venv."""
    books = work / "books"
    models = work / "models"
    books.mkdir(parents=True, exist_ok=True)
    models.mkdir(parents=True, exist_ok=True)
    book_path = books / f"{book}-{policies}.parquet"
    made: dict[str, Any] = {}
    if not book_path.exists():
        done = _core_tool(
            [
                str(core_venv / "bin/python"),
                "-P",
                "-c",
                _MAKE_BOOK,
                str(BENCH_DLR),
                book,
                str(policies),
                str(book_path),
            ],
            core_venv,
            ROW_TIMEOUT_S,
        )
        if done["returncode"] != 0:
            message = f"the book did not build:\n{done['stderr'][-2000:]}"
            raise RuntimeError(message)
        made = json.loads(done["stdout"].strip().splitlines()[-1])
        book_path.with_suffix(".json").write_text(json.dumps(made), encoding="utf-8")
    made = made or json.loads(
        book_path.with_suffix(".json").read_text(encoding="utf-8")
    )
    stem = f"{book}-{_grid_label(grid)}"
    model = models / f"{stem}.py"
    artifact = models / f"{stem}.artifact.json"
    if not artifact.exists():
        model.write_text(
            _MODEL.format(
                bench_dlr=str(BENCH_DLR), rated=book == "rated", ultimate_after=grid
            ),
            encoding="utf-8",
        )
        done = _core_tool(
            [
                str(core_venv / "bin/gspio"),
                "audit",
                "export",
                str(model),
                str(book_path),
                "--profile",
                "executable",
                "--policies",
                ":1",
                "--no-versions",
                "-o",
                str(artifact),
            ],
            core_venv,
            ROW_TIMEOUT_S,
        )
        if done["returncode"] != 0 or not artifact.exists():
            message = (
                f"the artifact did not export:\n{done['stdout'][-2000:]}"
                f"{done['stderr'][-2000:]}"
            )
            raise RuntimeError(message)
    return {
        "book_path": str(book_path),
        "model": str(model),
        "artifact": str(artifact),
        **made,
    }


def _polars_beside(  # noqa: PLR0913 -- one argument per thing a row names
    inputs: dict[str, Any],
    book: str,
    grid: int | None,
    policies: int,
    *,
    work: Path,
    core_venv: Path,
    timeout_s: float,
) -> dict[str, Any]:
    """Run Polars on the row's model: the wall of gspio run and the bench's phases."""
    out = work / "polars.parquet"
    wall = _core_tool(
        [
            str(core_venv / "bin/gspio"),
            "run",
            inputs["model"],
            inputs["book_path"],
            "-o",
            str(out),
        ],
        core_venv,
        timeout_s,
    )
    out.unlink(missing_ok=True)
    measured: dict[str, Any] = (
        {
            "wall_s": wall["seconds"],
            "wall_peak_rss_mb": wall["peak_rss_mb"],
        }
        if wall["returncode"] == 0
        else {
            "wall": _failure(wall, timeout_s),
            "wall_s": None,
            "wall_peak_rss_mb": wall["peak_rss_mb"],
        }
    )
    bench = _core_tool(
        [
            str(core_venv / "bin/python"),
            str(BENCH_DLR),
            f"--n={policies}",
            f"--book={book}",
            f"--grid={_grid_label(grid)}",
            "--repeat=3",
        ],
        core_venv,
        timeout_s,
    )
    if bench["returncode"] != 0:
        return {**measured, "fold": _failure(bench, timeout_s), "fold_s": None}
    read = json.loads(bench["stdout"].strip().splitlines()[-1])
    return {
        **measured,
        "k": read["k"],
        "fold_s": read["phases_s"]["fold"]["median"],
        "model_s": read["model_s"]["median"],
        "collect_s": read["collect_s"]["median"],
        "fold_peak_rss_mb": bench["peak_rss_mb"],
        "anchor_gaps": read.get("anchor_gaps"),
    }


def _agreement(
    inputs: dict[str, Any],
    *,
    work: Path,
    core_venv: Path,
    timeout_s: float,
) -> dict[str, Any]:
    """Take a fresh every-node Polars file and compare this device's run with it."""
    reference = work / "agreement-reference.parquet"
    done = _core_tool(
        [
            str(core_venv / "bin/gspio"),
            "run",
            "--every-node",
            inputs["model"],
            inputs["book_path"],
            "-o",
            str(reference),
        ],
        core_venv,
        timeout_s,
    )
    if done["returncode"] != 0:
        return _failure(done, timeout_s)
    answer = _in_a_child(
        "agreement",
        [
            "--artifact",
            inputs["artifact"],
            "--book",
            inputs["book_path"],
            "--reference",
            str(reference),
        ],
        None,
        timeout_s,
    )
    reference.unlink(missing_ok=True)
    return answer


def _projected_past(
    rows: list[dict[str, Any]],
    book: str,
    grid: int | None,
    policies: int,
    limit_s: float,
) -> str | None:
    """Return why a row would plainly run past the limit, or None where it would not.

    The projection reads the largest row of the same product already measured
    and scales its wall by policies, the only thing that scales a wall that has
    no compile left in it.
    """
    earlier = [
        row
        for row in rows
        if row["book"] == book
        and row["grid"] == grid
        and row["policies"] < policies
        and isinstance(row.get("wall", {}).get("wall_s"), float)
    ]
    if not earlier:
        return None
    nearest = max(earlier, key=lambda row: row["policies"])
    projected = nearest["wall"]["wall_s"] * policies / nearest["policies"]
    if projected <= limit_s:
        return None
    return (
        f"projected at {projected:.0f} s from {nearest['policies']:,} policies' "
        f"{nearest['wall']['wall_s']:.1f} s, past the limit of {limit_s:g} s"
    )


def _measured_row(
    spec: tuple[str, int | None, int],
    *,
    context: dict[str, Any],
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Return every figure one row produces; never raises for a row that failed."""
    book, grid, policies = spec
    work: Path = context["work"]
    core_venv: Path = context["core_venv"]
    limit: float = context["timeout_s"]
    environment = {
        **context["environment"],
        "load_before": list(os.getloadavg()),
    }
    row: dict[str, Any] = {
        "key": _row_key(book, grid, policies),
        "book": book,
        "grid": grid,
        "grid_label": _grid_label(grid),
        "policies": policies,
        "environment": environment,
    }
    why = _projected_past(rows, book, grid, policies, limit)
    if why is not None:
        row |= {"outcome": "not-reached", "reason": why}
        environment["load_after"] = list(os.getloadavg())
        return row
    try:
        inputs = _prepared_inputs(book, grid, policies, work=work, core_venv=core_venv)
    except RuntimeError as error:
        return row | {"outcome": "failed", "error": str(error)}
    row |= {
        "cohorts": inputs["cohorts"],
        "policy_months": inputs["policy_months"],
    }
    cache = work / f"cache-{book}-{_grid_label(grid)}-{policies}"
    shutil.rmtree(cache, ignore_errors=True)
    arguments = [
        "--artifact",
        inputs["artifact"],
        "--book",
        inputs["book_path"],
        "--grid-value",
        _grid_label(grid),
    ]
    row["cold"] = _in_a_child("compile", arguments, cache, limit)
    row["cached"] = _in_a_child("compile", arguments, cache, limit)
    if row["cold"]["outcome"] != "measured":
        row |= {"outcome": row["cold"]["outcome"], "reason": "the cold compile"}
    else:
        row["warm"] = _in_a_child("warm", arguments[:4], cache, limit)
        results = work / f"results-{row['key'].replace(':', '-')}.parquet"
        row["wall"] = _in_a_child(
            "wall", [*arguments[:4], "--out", str(results)], cache, limit
        )
        results.unlink(missing_ok=True)
        row["wall"]["wall_s"] = (
            row["wall"]["process_s"] if row["wall"]["outcome"] == "measured" else None
        )
        row["polars"] = _polars_beside(
            inputs,
            book,
            grid,
            policies,
            work=work,
            core_venv=core_venv,
            timeout_s=limit,
        )
        if policies == AGREEMENT_AT:
            row["agreement"] = _agreement(
                inputs, work=work, core_venv=core_venv, timeout_s=limit
            )
        row["outcome"] = (
            "measured"
            if row["wall"]["outcome"] == "measured"
            and row["warm"]["outcome"] == "measured"
            else (
                row["wall"]["outcome"]
                if row["wall"]["outcome"] != "measured"
                else row["warm"]["outcome"]
            )
        )
    shutil.rmtree(cache, ignore_errors=True)
    environment["load_after"] = list(os.getloadavg())
    return row


# --- the report --------------------------------------------------------------------


def _fmt(value: float | None, digits: int = 2) -> str:
    """Return a figure for a table cell, or a dash where there is none."""
    return "—" if value is None else f"{value:,.{digits}f}"


def _seconds(value: float | None) -> str:
    """Return seconds for a table cell, keeping small figures readable."""
    if value is None:
        return "—"
    return f"{value:.1f}" if value >= 1 else f"{value:.3f}"


def _program_summary(cold: dict[str, Any]) -> tuple[str, str, str]:
    """Return a row's buckets, its batch sizes and its widest cells per row."""
    groups = cold.get("groups") or []
    if not groups:
        return "—", "—", "—"
    return (
        ",".join(str(g["bucket"]) for g in groups),
        ",".join(str(g["batch_policies"]) for g in groups),
        f"{max(g['cells_per_row'] for g in groups):,}",
    )


def _jax_per_row_us(row: dict[str, Any]) -> float | None:
    """Return the region pass's seconds per policy, in microseconds."""
    warm = row.get("warm") or {}
    if warm.get("outcome") != "measured":
        return None
    net = warm.get("region_net_s")
    return None if net is None else float(net) / row["policies"] * 1e6


def _polars_per_cohort_us(row: dict[str, Any]) -> float | None:
    """Return Polars' fold seconds per cohort, in microseconds."""
    polars = row.get("polars") or {}
    fold = polars.get("fold_s")
    if fold is None or not polars.get("k"):
        return None
    return float(fold) / polars["k"] * 1e6


def _wall_ratio(row: dict[str, Any]) -> float | None:
    """Return JAX's wall over Polars' wall through their own commands."""
    wall = (row.get("wall") or {}).get("wall_s")
    polars = (row.get("polars") or {}).get("wall_s")
    if wall is None or not polars:
        return None
    return float(wall) / float(polars)


def _table_lines(rows: list[dict[str, Any]]) -> list[str]:
    """Return the matrix as a Markdown table, one line per row."""
    lines = [
        (
            "| book | grid | N | cohorts | outcome | buckets | batch | cells per row "
            "| programs | cold compile s | cached s | warm batch s | region s "
            "| region µs/policy | audit run s | JAX host RSS peak MB "
            "| device peak MB | Polars s | Polars host RSS peak MB "
            "| Polars fold µs/cohort | wall ratio | N/k | worst ratio | -0.0 |"
        ),
        (
            "|---|---|---:|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:"
            "|---:|---:|---:|---:|---:|---:|---:|---:|"
        ),
    ]
    for row in rows:
        cold, warm, wall, polars = (row.get(step) or {} for step in _STEPS)
        cached = row.get("cached") or {}
        buckets, batches, cells = _program_summary(cold)
        agreement = row.get("agreement") or {}
        worst = agreement.get("worst_ratio")
        zeros = agreement.get("negative_zeros")
        cohorts = row.get("cohorts")
        ratio_n_k = None if not cohorts else row["policies"] / cohorts
        lines.append(
            f"| {row['book']} | {row['grid_label']} | {row['policies']:,} "
            f"| {cohorts if cohorts is not None else '—'} | {row['outcome']} "
            f"| {buckets} | {batches} | {cells} "
            f"| {cold.get('programs_compiled', '—')} "
            f"| {_seconds(cold.get('seconds_compiling'))} "
            f"| {_seconds(cached.get('seconds_in_programs'))} "
            f"| {_seconds(warm.get('warm_median_s'))} "
            f"| {_seconds(warm.get('region_net_s'))} "
            f"| {_fmt(_jax_per_row_us(row), 1)} "
            f"| {_seconds(wall.get('wall_s'))} "
            f"| {_fmt(wall.get('peak_rss_mb'), 0)} "
            f"| {_fmt(wall.get('device_peak_mb'), 0)} "
            f"| {_seconds(polars.get('wall_s'))} "
            f"| {_fmt(polars.get('wall_peak_rss_mb'), 0)} "
            f"| {_fmt(_polars_per_cohort_us(row), 1)} "
            f"| {_fmt(_wall_ratio(row), 1)} "
            f"| {_fmt(ratio_n_k, 1)} "
            f"| {'—' if worst is None else f'{worst:.2e}'} "
            f"| {'—' if zeros is None else zeros} |"
        )
    return lines


_STEPS = ("cold", "warm", "wall", "polars")


def _multiple_of_n_over_k(row: dict[str, Any]) -> float | None:
    """Return the region pass over Polars' fold phase, as a multiple of N/k."""
    fold = (row.get("polars") or {}).get("fold_s")
    net = (row.get("warm") or {}).get("region_net_s")
    if not fold or net is None or not row.get("cohorts"):
        return None
    return float(net) / float(fold) / (row["policies"] / row["cohorts"])


def _verdict(multiple: float) -> str:
    """Return what a multiple of N/k says of the claim, reading a factor of two."""
    if multiple > FACTOR:
        return "does not hold, the region pass being well above N/k"
    if multiple < 1 / FACTOR:
        return "does not hold, the region pass being well below N/k"
    return "holds within a factor of two"


def _row_sentence(row: dict[str, Any]) -> str | None:
    """Return one measured row's reading against the ratio of policies to cohorts."""
    multiple = _multiple_of_n_over_k(row)
    per_policy = _jax_per_row_us(row)
    per_cohort = _polars_per_cohort_us(row)
    walls = _wall_ratio(row)
    if multiple is None or per_policy is None or per_cohort is None or walls is None:
        return None
    expected = row["policies"] / row["cohorts"]
    return (
        f"- **{row['policies']:,} policies, {row['cohorts']} cohorts "
        f"(N/k = {expected:,.1f}):** the region pass takes {per_policy:,.0f} µs a "
        f"policy, against {per_cohort:,.0f} µs a cohort for Polars' fold phase; "
        f"region over fold is {multiple * expected:,.1f}, which is "
        f"{multiple:.2f} times N/k. The claim {_verdict(multiple)}. The whole run "
        f"through `audit run` is {walls:,.1f} times `gspio run`."
    )


def _product_name(book: str, grid: int | None) -> str:
    """Return how a heading names one book on one grid."""
    return f"The {book} book, {_grid_name(grid)}"


def _grid_name(grid: int | None) -> str:
    """Return a clock's grid in words."""
    return "on the full grid" if grid is None else f"pooled from {grid} months"


def _per_row_verdicts(rows: list[dict[str, Any]]) -> list[str]:
    """Say, row by row and product by product, what the cost per policy comes to."""
    products = list(dict.fromkeys((row["book"], row["grid"]) for row in rows))
    said: list[str] = []
    for book, grid in products:
        measured = [
            row
            for row in rows
            if (row["book"], row["grid"]) == (book, grid)
            and row["outcome"] == "measured"
        ]
        sentences = [one for one in map(_row_sentence, measured) if one is not None]
        if not sentences:
            continue
        said += [f"**{_product_name(book, grid)}.**", "", *sentences, ""]
        multiples = [
            one
            for one in (_multiple_of_n_over_k(row) for row in measured)
            if one is not None
        ]
        held = sum(1 / FACTOR <= one <= FACTOR for one in multiples)
        said += [
            (
                "Across these rows the multiple of N/k runs from "
                f"{min(multiples):.2f} to {max(multiples):.2f}; the claim holds on "
                f"{held} of {len(multiples)}."
            ),
            "",
        ]
    return said


def _memory_lines(rows: list[dict[str, Any]]) -> list[str]:
    """Set the full-grid rows' memory against the README's arithmetic."""
    readme_mb = (README_T + 1) ** 2 * 8 / BYTES_PER_MB
    lines = [
        (
            f"The README's arithmetic is one full-grid history at `T_b = {README_T}`: "
            f"`({README_T} + 1)^2 * 8` bytes, {readme_mb:.2f} MB. The compiled "
            "program reports its own temporaries per policy; the histories it holds "
            "are the lives and the values, so temporaries over one history counts "
            "them. The bucket a policy lands in is not always its term: a 480-month "
            "term has 481 boundaries and rounds up to the 600 bucket. The batch is "
            "the size the program's own temporaries chose against the 2 GiB budget."
        ),
        "",
        (
            "| row | bucket | group | batch | temporaries MB/policy "
            "| one history MB (this bucket) | temporaries / one history "
            "| one history MB at T_b = 480 | JAX host RSS peak MB |"
        ),
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    multiples: list[float] = []
    for row in rows:
        if row["grid"] is not None or row["outcome"] != "measured":
            continue
        cold = row["cold"]
        wall = row.get("wall") or {}
        for group in cold.get("groups") or []:
            temporaries = group["bytes_per_policy"] / BYTES_PER_MB
            history = group["one_history_mb"]
            if history:
                multiples.append(temporaries / history)
            lines.append(
                f"| {row['key']} | {group['bucket']} | {group['group_policies']:,} "
                f"| {group['batch_policies']} | {temporaries:.2f} | {history:.2f} "
                f"| {temporaries / history if history else 0:.2f} "
                f"| {readme_mb:.2f} "
                f"| {_fmt(wall.get('peak_rss_mb'), 0)} |"
            )
    if multiples:
        lines += [
            "",
            (
                f"Across the full-grid groups the program's temporaries are "
                f"{min(multiples):.1f} to {max(multiples):.1f} times one history, so "
                "the README's figure is the size of one history and a policy costs "
                "that many of them; the batch is sized from the temporaries."
            ),
        ]
    lines += _at_the_readme_bucket(rows)
    return lines


def _at_the_readme_bucket(rows: list[dict[str, Any]]) -> list[str]:
    """Say what a policy in the README's own bucket cost, and the batch it took."""
    for row in rows:
        if row["grid"] is not None or row["outcome"] != "measured":
            continue
        for group in row["cold"].get("groups") or []:
            if group["bucket"] != README_T:
                continue
            per_policy = group["bytes_per_policy"] / BYTES_PER_MB
            batch = group["batch_policies"]
            return [
                "",
                (
                    f"At `T_b = {README_T}` a policy holds {per_policy:.1f} MB of "
                    f"temporaries, so its batch of {batch} is "
                    f"{per_policy * batch / 1024:.1f} GB against the 2 GiB budget: "
                    "256 is the narrowest row of the batch grid, and the engine "
                    "takes it when no row fits. The figure of about 1.8 MB is "
                    f"{(README_T + 1) ** 2 * 8 / 1e6:.2f} MB in decimal megabytes "
                    "and 1.77 in the binary megabytes these tables use."
                ),
            ]
    return []


def _environment_lines(environment: dict[str, Any]) -> list[str]:
    """Return the header that places every figure below it."""
    return [
        (
            f"- **Device** {environment['backend']}: "
            f"{', '.join(sorted(set(environment['device_kinds'])))}; "
            f"float64 {'on' if environment['x64'] else 'OFF'}"
        ),
        (
            f"- **Versions** jax {environment['jax']}, jaxlib {environment['jaxlib']}, "
            f"polars {environment['polars']}, Python {environment['python']}"
        ),
        (
            f"- **Extension** `{environment['extension_sha256_16']}` (engine venv), "
            f"`{environment['core_extension_sha256_16']}` (core venv, imported "
            f"from {environment['core_imported_from']})"
        ),
        (
            f"- **CPU** {environment['cpu_model']}, `os.cpu_count()` "
            f"{environment['cpu_count']}"
        ),
        (
            f"- **XLA_FLAGS** `{environment['xla_flags'] or '(unset)'}`, "
            "`XLA_PYTHON_CLIENT_PREALLOCATE` "
            f"`{environment['preallocate'] or '(unset)'}`"
        ),
        (
            f"- **Commit** `{environment['commit'][:8]}`"
            f"{' with uncommitted changes' if environment['dirty'] else ''}; "
            f"probe `{environment['probe_sha256_16']}`"
        ),
    ]


def _report_text(report: dict[str, Any]) -> str:
    """Return the Markdown: the matrix, the per-row cost and the memory."""
    rows: list[dict[str, Any]] = report["rows"]
    lines = [
        "# The state-graph reserve on the JAX engine",
        "",
        (
            f"Measured {report['date']} by `bench/state_graph_probe.py`. Each step of "
            "each row ran in a fresh process on this machine, one row after the "
            "other. It asserts no time; the figures are read, not judged."
        ),
        "",
    ]
    if report.get("environment"):
        lines += [*_environment_lines(report["environment"]), ""]
    lines += [
        "## The matrix",
        "",
        (
            "The disabled life reserve of `bench_dlr.py`: the simple book "
            "(36 issue ages) pooled from 24 months, the rated book (up to 856 "
            "cohorts) pooled from 60, the earliest exact rung; and the full-grid "
            "product, the ceiling. *Cold compile* is every program the row builds, "
            "over an empty compile cache, and *cached* the same programs loaded "
            "back from it, each in a fresh process. *Warm batch* is the median of "
            "five runs of one batch of the widest bucket, each ending in "
            "`block_until_ready` on every output. *Region* is every batch run and "
            "read back, nothing published, the programs loaded from the cache in "
            "it set aside. *Region µs/policy* is the region's seconds over the book's "
            "policies: settling, every node and read-back, not the fold alone. "
            "*audit run* is the whole command in a fresh process, with a "
            "persistent cache already filled. *JAX host RSS peak* is that "
            "process's `ru_maxrss`; *device peak* is the device's "
            "`peak_bytes_in_use` over it, where the backend reports one (a dash "
            "where it does not). *Polars* is "
            "`gspio run` through the core's venv in this session, and "
            "*Polars fold µs/cohort* its fold phase alone, from `bench_dlr`, over "
            "its cohorts. "
            "*wall ratio* is JAX's `audit run` over Polars' `gspio run`; "
            "*worst ratio* and *-0.0* are the agreement at 1,000 policies, on this "
            "device, against a fresh every-node reference; *-0.0* counts the cells "
            "JAX publishes as -0.0 where Polars holds +0.0."
        ),
        "",
        *_table_lines(rows),
        "",
        "## What folding per row costs",
        "",
        (
            "This engine folds every policy, under `vmap`, never grouping them by "
            "identical inputs. Polars folds each cohort once. The claim tested here "
            "is that on a book of few cohorts, which is the simple book's 36, the "
            "CPU is slower than Polars by about the ratio of policies to cohorts, "
            "N/k. Each row reads the region pass, which is settling, every node "
            "and read-back, over Polars' fold phase alone, as a multiple of N/k; "
            "the claim holds where that multiple is within a factor of two of 1. "
            "The last sentence of each row is the walls of the two commands."
        ),
        "",
    ]
    verdicts = _per_row_verdicts(rows)
    lines += verdicts or ["No row was measured.", ""]
    lines += ["## The memory of the full grid", "", *_memory_lines(rows), ""]
    unreached = [row for row in rows if row["outcome"] != "measured"]
    if unreached:
        lines += ["## Rows not measured", ""]
        for row in unreached:
            said = row.get("reason") or row.get("error") or row["outcome"]
            lines.append(f"- `{row['key']}`: {row['outcome']}: {said}")
        lines.append("")
    return "\n".join(lines) + "\n"


def _written(directory: Path, name: str, report: dict[str, Any]) -> None:
    """Write the report as it stands, whole, renamed into place."""
    directory.mkdir(parents=True, exist_ok=True)
    stem = directory / f"{report['date']}-{name}"
    for path, text in (
        (stem.with_suffix(".json"), json.dumps(report, indent=2, default=str) + "\n"),
        (stem.with_suffix(".md"), _report_text(report)),
    ):
        working = path.with_name(f"{path.name}.unpublished")
        working.write_text(text, encoding="utf-8")
        working.replace(path)


def _core_extension(core_venv: Path, timeout_s: float) -> Path:
    """Return the extension the core's venv actually imports, wherever it stands."""
    done = _core_tool(
        [str(core_venv / "bin/python"), "-P", "-c", _CORE_EXTENSION],
        core_venv,
        timeout_s,
    )
    if done["returncode"] != 0:
        message = f"the core's extension could not be read:\n{done['stderr'][-2000:]}"
        raise RuntimeError(message)
    return Path(done["stdout"].strip().splitlines()[-1]).resolve()


def _environment(core_venv: Path, timeout_s: float) -> dict[str, Any]:
    """Return the environment one run records, read from a child of its own."""
    read = _in_a_child("environment", [], None, timeout_s)
    if read["outcome"] != "measured":
        message = f"the environment could not be read: {read}"
        raise RuntimeError(message)
    core_extension = _core_extension(core_venv, timeout_s)
    return {
        "backend": read["backend"],
        "device_kinds": read["device_kinds"],
        "x64": read["x64"],
        "jax": read["jax"],
        "jaxlib": read["jaxlib"],
        "polars": read["polars"],
        "python": read["python"],
        "extension_sha256_16": read["extension_sha256_16"],
        "core_extension_sha256_16": _sha256_16(core_extension),
        "core_imported_from": (
            "the venv's site-packages"
            if core_extension.is_relative_to(core_venv)
            else "the checkout"
        ),
        "core_venv": str(core_venv.relative_to(CHECKOUT))
        if core_venv.is_relative_to(CHECKOUT)
        else str(core_venv),
        "cpu_model": _cpu_model(),
        "cpu_count": os.cpu_count(),
        "xla_flags": os.environ.get("XLA_FLAGS", ""),
        "preallocate": os.environ.get("XLA_PYTHON_CLIENT_PREALLOCATE", ""),
        "commit": _git("rev-parse", "HEAD"),
        "dirty": bool(_git("status", "--porcelain")),
        "probe_sha256_16": _sha256_16(Path(__file__).resolve()),
    }


def _existing(directory: Path, name: str, date: str) -> dict[str, Any] | None:
    """Return a report already written today under this name, to keep its other rows."""
    path = directory / f"{date}-{name}.json"
    if not path.exists():
        return None
    read: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return read


def main(argv: list[str] | None = None) -> int:
    """Run the matrix, writing the report after every row."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--report",
        type=Path,
        default=None,
        help="directory the JSON and the Markdown are written into",
    )
    parser.add_argument(
        "--name",
        default="state-graph-jax",
        help="the file stem after the date; the GPU run says state-graph-gpu",
    )
    parser.add_argument(
        "--rows",
        default=None,
        help="comma-separated book:grid:policies; the whole matrix by default",
    )
    parser.add_argument("--work-dir", type=Path, default=None)
    parser.add_argument(
        "--timeout",
        type=float,
        default=ROW_TIMEOUT_S,
        help="seconds one process may take before the row is not reached",
    )
    parser.add_argument(
        "--core-venv",
        type=Path,
        default=CORE / ".venv",
        help="the core's venv, carrying the same wheel as this engine",
    )
    parser.add_argument("--child", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--artifact", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--book", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--reference", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--out", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--grid-value", default=None, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.child is not None:
        args.grid_value = (
            None if args.grid_value in (None, "full") else int(args.grid_value)
        )
        return _child(args)
    if args.report is None:
        parser.error("--report is required")

    specs = (
        [_parsed_row(text) for text in str(args.rows).split(",") if text.strip()]
        if args.rows
        else [
            (book, grid, policies) for book, grid, sizes in MATRIX for policies in sizes
        ]
    )
    work = (
        args.work_dir or Path(tempfile.mkdtemp(prefix="state-graph-probe-"))
    ).resolve()
    work.mkdir(parents=True, exist_ok=True)
    args.report, args.core_venv = args.report.resolve(), args.core_venv.resolve()
    date = datetime.datetime.now(tz=datetime.UTC).date().isoformat()
    environment = _environment(args.core_venv, args.timeout)
    report = _existing(args.report, args.name, date) or {
        "date": date,
        "environment": environment,
        "rows": [],
    }
    report["environment"] = environment
    context = {
        "work": work,
        "core_venv": args.core_venv,
        "timeout_s": args.timeout,
        "environment": environment,
    }
    _written(args.report, args.name, report)
    for spec in specs:
        key = _row_key(*spec)
        rows: list[dict[str, Any]] = [
            row for row in report["rows"] if row["key"] != key
        ]
        rows.append(_measured_row(spec, context=context, rows=rows))
        report["rows"] = rows
        _written(args.report, args.name, report)
    if args.work_dir is None:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
