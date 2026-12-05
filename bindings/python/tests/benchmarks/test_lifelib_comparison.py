# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0
"""The lifelib comparison compares like with like.

A baseline on rc3 (2026-11-15) found the published comparison
comparing unequal work above eight policies: a horizon shorter than the
policies' terms, generated policies already past their term, and no check
that the two engines' outputs agree.
"""

from __future__ import annotations

import datetime
import sys
from pathlib import Path

import polars as pl
import pytest
from evals.benchmarks.generate_model_points import (
    L4_VALUATION_DATE,
    generate_model_points,
    mortality_top_age,
)

from gaspatchio.tutorials import __file__ as _tutorials_init

_L4 = Path(_tutorials_init).parent / "level-4-lifelib" / "base"
_REPO = Path(__file__).resolve().parents[4]


def _months_left(points: pl.DataFrame) -> pl.Series:
    entry = points["entry_date"].str.to_date("%Y/%m/%d")
    elapsed = (L4_VALUATION_DATE.year * 12 + L4_VALUATION_DATE.month) - (
        entry.dt.year() * 12 + entry.dt.month()
    )
    return points["policy_term"] * 12 - elapsed


@pytest.mark.parametrize("n", [1_000, 10_000])
def test_every_generated_policy_is_inside_its_term(n: int) -> None:
    # A policy past its term projects nothing in gaspatchio and stays in
    # force in lifelib: 4.6 % of the old 100,000-policy file did.
    points = generate_model_points(
        pl.read_parquet(_L4 / "model_points.parquet"), n, within_term=True
    )

    assert _months_left(points).min() >= 1


@pytest.mark.parametrize("n", [1_000, 10_000])
def test_every_generated_policy_ends_inside_the_mortality_table(n: int) -> None:
    points = generate_model_points(
        pl.read_parquet(_L4 / "model_points.parquet"), n, within_term=True
    )

    end_age = points["age_at_entry"] + points["policy_term"]
    assert end_age.max() <= mortality_top_age()


def test_the_other_benchmarks_points_are_generated_as_before() -> None:
    # The generated files also feed the model, scenario, batch-search and
    # aggregation series: only the comparison's own files are kept inside
    # their term, so those series keep the work they have always measured.
    points = generate_model_points(
        pl.read_parquet(_L4 / "model_points.parquet"), 10_000
    )

    assert (_months_left(points) < 1).sum() > 0


def test_the_valuation_date_is_the_model_s() -> None:
    assert datetime.date(2024, 1, 1) == L4_VALUATION_DATE


def _the_same_answer(n: int = 3) -> tuple[pl.DataFrame, pl.DataFrame]:
    from evals.benchmarks.comparison_agreement import PAIRS

    values = {g: [1_000.0 * (i + 1) for i in range(n)] for g in PAIRS}
    ids = {"point_id": list(range(1, n + 1))}
    gaspatchio = pl.DataFrame(ids | values)
    lifelib = pl.DataFrame(ids | {lib: values[g] for g, lib in PAIRS.items()})
    return gaspatchio, lifelib


def test_the_same_present_values_agree() -> None:
    from evals.benchmarks.comparison_agreement import agreement

    gaspatchio, lifelib = _the_same_answer()

    found = agreement(gaspatchio, lifelib)

    assert found["agree"] is True
    assert found["values"] == 27
    assert found["over"] == 0


def test_one_value_beyond_the_tolerance_disagrees() -> None:
    # The tutorial reconciles to 0.0001 % of the lifelib value; 0.001 % is
    # ten times that.
    from evals.benchmarks.comparison_agreement import agreement

    gaspatchio, lifelib = _the_same_answer()
    gaspatchio = gaspatchio.with_columns(
        pl.when(pl.col("point_id") == 2)
        .then(pl.col("pv_claims_death") * 1.00001)
        .otherwise(pl.col("pv_claims_death"))
    )

    found = agreement(gaspatchio, lifelib)

    assert found["agree"] is False
    assert found["over"] == 1
    assert found["by_quantity"]["pv_claims_death"]["over"] == 1


def test_a_policy_one_engine_left_out_disagrees() -> None:
    from evals.benchmarks.comparison_agreement import agreement

    gaspatchio, lifelib = _the_same_answer()

    found = agreement(gaspatchio.filter(pl.col("point_id") != 3), lifelib)

    assert found["agree"] is False
    assert found["gaspatchio_rows"] == 2
    assert found["lifelib_rows"] == 3


def test_peak_memory_is_the_process_s_resident_peak() -> None:
    # tracemalloc counts Python's own allocations, not Polars' buffers; the
    # process's resident peak counts both.
    from evals.benchmarks.comparison_one import peak_rss_mb

    assert peak_rss_mb() > 10.0


def test_one_gaspatchio_measurement_writes_its_record_and_values(
    tmp_path: Path,
) -> None:
    import json
    import os
    import subprocess
    import sys

    from evals.benchmarks.comparison_agreement import PAIRS

    one = _REPO / "evals" / "benchmarks" / "comparison_one.py"
    record, values = tmp_path / "record.json", tmp_path / "values.parquet"
    env = os.environ | {"PYTHONPATH": str(_REPO / "bindings" / "python")}

    ran = subprocess.run(  # noqa: S603 -- this repository's own script
        [
            sys.executable,
            str(one),
            "gaspatchio",
            "--model",
            str(_L4 / "model.py"),
            "--points",
            str(_L4 / "model_points.parquet"),
            "--record",
            str(record),
            "--values",
            str(values),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert ran.returncode == 0, ran.stderr[-2000:]
    said = json.loads(record.read_text())
    assert said["engine"] == "gaspatchio"
    assert said["time_s"] > 0
    assert said["peak_rss_mb"] > 0
    assert said["policies"] == 8
    written = pl.read_parquet(values)
    assert written.columns == ["point_id", *PAIRS]
    assert written.height == 8


def test_the_horizon_covers_the_longest_term() -> None:
    # The tutorial's 82 months is right for its eight policies only; lifelib
    # projects every policy to the end of its term.
    from evals.benchmarks.run_comparison_benchmarks import horizon_months

    points = pl.DataFrame({"policy_term": [5, 30, 12]})

    assert horizon_months(points) == 360


def test_every_size_above_eight_runs_on_generated_points() -> None:
    # The tutorial's own 1,000-policy file has 60-year terms that run past
    # the mortality table, and its 10,000-policy file holds policies already
    # past their term.
    from evals.benchmarks import run_comparison_benchmarks as bench

    assert bench.points_for(8) == bench.L4_BASE_DIR / "model_points.parquet"
    generated = bench.GENERATED_DIR
    assert bench.points_for(1_000) == generated / "comparison_l4_1k.parquet"
    assert bench.points_for(10_000) == generated / "comparison_l4_10k.parquet"
    assert bench.points_for(100_000) == generated / "comparison_l4_100k.parquet"


def test_a_size_publishes_its_medians_and_peak_memory() -> None:
    from evals.benchmarks.run_comparison_benchmarks import flat_entries, summary

    gaspatchio = summary(
        [
            {"time_s": 0.40, "peak_rss_mb": 610.0, "setup_s": 0.4},
            {"time_s": 0.30, "peak_rss_mb": 600.0, "setup_s": 0.4},
            {"time_s": 0.35, "peak_rss_mb": 620.0, "setup_s": 0.4},
        ]
    )
    lifelib = summary(
        [
            {"time_s": 2.1, "peak_rss_mb": 800.0, "setup_s": 0.2},
            {"time_s": 2.0, "peak_rss_mb": 820.0, "setup_s": 0.2},
            {"time_s": 2.2, "peak_rss_mb": 810.0, "setup_s": 0.2},
        ]
    )
    scale = {
        "scale": 10_000,
        "label": "10K",
        "gaspatchio": gaspatchio,
        "lifelib": lifelib,
        "agreement": {"agree": True},
        "error": None,
    }

    flat = {e["name"]: e for e in flat_entries([scale])}

    assert flat["gaspatchio/10K-points"]["value"] == 0.35
    assert flat["lifelib/10K-points"]["value"] == 2.1
    assert flat["speedup/10K"]["value"] == 6.0
    assert flat["gaspatchio/10K-peak-memory"] == {
        "name": "gaspatchio/10K-peak-memory",
        "unit": "MB",
        "value": 610.0,
    }
    assert flat["lifelib/10K-peak-memory"]["value"] == 810.0
    assert flat["gaspatchio-setup"]["value"] == 0.4


def test_a_size_that_disagrees_fails_the_run() -> None:
    from evals.benchmarks.run_comparison_benchmarks import why_it_fails

    agreed = {"label": "8", "agreement": {"agree": True}, "error": None}
    differed = {
        "label": "10K",
        "agreement": {"agree": False, "over": 2_652, "values": 90_000},
        "error": None,
    }
    broke = {"label": "100K", "agreement": None, "error": "timeout"}

    assert why_it_fails([agreed]) == []
    reasons = why_it_fails([agreed, differed, broke])
    assert len(reasons) == 2
    assert "10K" in reasons[0]
    assert "2,652 of 90,000" in reasons[0]
    assert "100K" in reasons[1]
    assert "timeout" in reasons[1]


def test_a_repeated_policy_cannot_stand_in_for_a_missing_one() -> None:
    # Policies 1, 2, 3 against 1, 2, 2: three rows each, every joined value
    # equal, and policy 3 is missing from lifelib's answer.
    from evals.benchmarks.comparison_agreement import agreement

    gaspatchio, lifelib = _the_same_answer()
    lifelib = pl.concat(
        [
            lifelib.filter(pl.col("point_id") != 3),
            lifelib.filter(pl.col("point_id") == 2),
        ]
    )

    found = agreement(gaspatchio, lifelib)

    assert found["agree"] is False


@pytest.mark.skipif(sys.platform != "linux", reason="Linux carries ru_maxrss over exec")
def test_a_child_s_peak_memory_is_not_its_parent_s() -> None:
    # On Linux a new program's ru_maxrss starts at its parent's peak: a run
    # measured in a child after the orchestrator peaked would report the
    # orchestrator's memory as the engine's.
    import subprocess

    child = (
        "import sys; sys.path.insert(0, sys.argv[1]);"
        "from evals.benchmarks.comparison_one import peak_rss_mb; print(peak_rss_mb())"
    )
    parent = (
        "import subprocess, sys;"
        "held = bytearray(400 * 2**20);"
        "held[::4096] = b'x' * len(held[::4096]); del held;"
        f"subprocess.run([sys.executable, '-c', {child!r}, sys.argv[1]], check=True)"
    )

    ran = subprocess.run(  # noqa: S603 -- this test's own interpreter
        [sys.executable, "-c", parent, str(_REPO)],
        capture_output=True,
        text=True,
        check=True,
    )

    assert float(ran.stdout.strip()) < 200.0


def test_lifelib_runs_on_a_copy_so_a_killed_run_leaves_the_checkout_alone(
    tmp_path: Path,
) -> None:
    # The run rewrites lifelib's model points and patches its scenario count.
    # On a hard kill no restore runs: on a copy, the checkout is untouched.
    from evals.benchmarks.run_comparison_benchmarks import (
        lifelib_mp_csv,
        lifelib_workspace,
    )

    source = tmp_path / "benchmarks-checkout"
    (source / "model_point_data").mkdir(parents=True)
    (source / ".git").mkdir()
    lifelib_mp_csv(source).write_text("point_id\n1\n")

    copy = lifelib_workspace(source, tmp_path / "work")
    lifelib_mp_csv(copy).write_text("point_id\n1\n2\n")

    assert copy != source
    assert not (copy / ".git").exists()
    assert lifelib_mp_csv(source).read_text() == "point_id\n1\n"
