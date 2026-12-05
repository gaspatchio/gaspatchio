# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The book's time, projected from the trial batches an auto run sized itself on.

Ruled 2026-11-20: the seeds are timed over a batch's whole cycle, so
the book's time is the seeds' time, plus a batch's fixed time for each batch
the book would take, plus the per-policy time for each of its policies. Where
the seeds give no positive time a policy, nothing is projected.
"""

from __future__ import annotations

import math
from textwrap import dedent
from typing import TYPE_CHECKING

import polars as pl

from gaspatchio import runner
from gaspatchio.runner import (
    ModelRunConfig,
    RunSizing,
    project_book_seconds,
    run_model_in_batches,
)

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

_DOUBLED = """
    def main(af):
        af.doubled_sum_assured = af.sum_assured * 2.0
        return af
"""
_GIB = 2**30


def _seed(policies: int, seconds: float) -> runner._Seed:
    return runner._Seed(  # noqa: SLF001 -- the sizer's own record
        policies=policies,
        peak_bytes=200 * 2**20 + policies * 4 * 2**10,
        result_bytes=policies * 2**10,
        seconds=seconds,
        exact=True,
    )


def _sizing(*seeds: runner._Seed, seconds: float = 50.0) -> RunSizing:
    return RunSizing(seeds_seconds=seconds, budget_bytes=8 * _GIB, seeds=seeds)


def test_the_book_s_time_is_the_seeds_and_a_fixed_and_per_policy_time_a_batch() -> None:
    # The first seed is the process's first call of main(), slow on what it
    # does once: the line is drawn through the seeds after it.
    seeds = (
        _seed(25, 9.0),
        _seed(100, 2.0 + 100 * 0.01),
        _seed(4_096, 2.0 + 4_096 * 0.01),
    )
    sizing = _sizing(*seeds)
    _, batch = runner._the_sizes_for(seeds, 100_000, 8 * _GIB)  # noqa: SLF001

    projected = project_book_seconds(sizing, 100_000)

    assert projected.not_projected is None
    assert projected.batch == batch
    assert math.isclose(projected.fixed_seconds, 2.0)
    assert math.isclose(projected.seconds_per_policy, 0.01)
    assert projected.seconds is not None
    assert math.isclose(
        projected.seconds, 50.0 + math.ceil(100_000 / batch) * 2.0 + 100_000 * 0.01
    )


def test_two_trial_batches_project_the_book_from_the_line_through_them() -> None:
    # Ruled 2026-11-22: the guard against two seeds is dropped; the rule ruled
    # 2026-11-20 was measured on the last two, whichever they are.
    seeds = (_seed(25, 2.0 + 25 * 0.01), _seed(100, 2.0 + 100 * 0.01))
    sizing = _sizing(*seeds)
    _, batch = runner._the_sizes_for(seeds, 100_000, 8 * _GIB)  # noqa: SLF001

    projected = project_book_seconds(sizing, 100_000)

    assert projected.not_projected is None
    assert projected.batch == batch
    assert math.isclose(projected.fixed_seconds, 2.0)
    assert math.isclose(projected.seconds_per_policy, 0.01)


def test_seeds_that_give_no_time_a_policy_project_nothing() -> None:
    projected = project_book_seconds(
        _sizing(_seed(25, 3.0), _seed(100, 3.0), _seed(4_096, 3.0)), 100_000
    )

    assert projected.seconds is None
    assert projected.not_projected == "the trial batches gave no time per policy"


def test_no_trial_batches_project_nothing() -> None:
    # One seed draws no line.
    for sizing in (None, _sizing(), _sizing(_seed(25, 1.0))):
        projected = project_book_seconds(sizing, 100_000)

        assert projected.seconds is None
        assert projected.not_projected == "too few policies given for trial batches"


def test_an_auto_run_carries_what_its_trial_batches_took(tmp_path: Path) -> None:
    (tmp_path / "model.py").write_text(dedent(_DOUBLED))
    pl.DataFrame(
        {
            "policy_id": list(range(1, 2_001)),
            "sum_assured": [1_000.0 * (i % 97 + 1) for i in range(2_000)],
        }
    ).write_parquet(tmp_path / "book.parquet")
    config = ModelRunConfig(
        directory=tmp_path,
        model_file="model.py",
        model_points_file=str(tmp_path / "book.parquet"),
        mode="optimize",
    )

    ran = run_model_in_batches(config, batch_size="auto")

    assert ran.sizing is not None
    assert [seed.policies for seed in ran.sizing.seeds][:2] == [25, 100]
    assert ran.sizing.seeds_seconds >= sum(seed.seconds for seed in ran.sizing.seeds)


def test_a_told_batch_size_runs_no_trial_batches(tmp_path: Path) -> None:
    (tmp_path / "model.py").write_text(dedent(_DOUBLED))
    pl.DataFrame(
        {"policy_id": [1, 2, 3], "sum_assured": [1.0, 2.0, 3.0]}
    ).write_parquet(tmp_path / "book.parquet")
    config = ModelRunConfig(
        directory=tmp_path,
        model_file="model.py",
        model_points_file=str(tmp_path / "book.parquet"),
        mode="optimize",
    )

    assert run_model_in_batches(config, batch_size=2).sizing is None


def test_a_book_no_batch_of_which_fits_is_not_projected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The writer's reserve grows with the book, so a million-policy book can
    # hold no batch where the sample held one: the grade has finished, and
    # its projection says so rather than raising.
    from gaspatchio.scenarios._memory import IrreducibleCellError

    def no_batch(*_args: object) -> tuple[int, int]:
        msg = "one policy is more than the budget"
        raise IrreducibleCellError(msg)

    monkeypatch.setattr(runner, "_the_sizes_for", no_batch)
    seeds = (_seed(25, 9.0), _seed(100, 3.0), _seed(4_096, 43.0))

    projected = project_book_seconds(_sizing(*seeds), 1_000_000)

    assert projected.seconds is None
    assert projected.not_projected == (
        "no batch of a 1,000,000-policy book fits this machine's memory budget"
    )


def _book_of(tmp_path: Path, n: int) -> ModelRunConfig:
    (tmp_path / "model.py").write_text(dedent(_DOUBLED))
    pl.DataFrame(
        {
            "policy_id": list(range(1, n + 1)),
            "sum_assured": [1_000.0 * (i % 97 + 1) for i in range(n)],
        }
    ).write_parquet(tmp_path / "book.parquet")
    return ModelRunConfig(
        directory=tmp_path,
        model_file="model.py",
        model_points_file=str(tmp_path / "book.parquet"),
        mode="optimize",
    )


def test_a_run_seeded_for_a_larger_book_seeds_as_that_book_would(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Ruled 2026-11-22: a 2,000-policy book fits after the seeds of 25 and 100,
    # whose line is the first call's warm-up; seeded for 100,000 it goes on
    # as run -o would for that book, up to half the policies it has. The
    # seeds are the sizer's record, made up so its decisions are pinned: 200
    # MB fixed and 4 KB a policy under a 600 MB budget hold the 2,000 and
    # not the 100,000.
    def measured(
        _config: object,
        _book: object,
        _model: object,
        size: int,
        *_a: object,
        **_k: object,
    ) -> runner._Seed:
        return _seed(size, 0.1 + size * 1e-4)

    monkeypatch.setattr(runner, "_a_seed", measured)
    monkeypatch.setattr(
        runner._auto_batch,  # noqa: SLF001 -- the sizer's own budget
        "memory_budget_bytes",
        lambda _fraction: 600 * 2**20,
    )
    config = _book_of(tmp_path, 2_000)

    alone = run_model_in_batches(config, batch_size="auto")
    seeded = run_model_in_batches(config, batch_size="auto", seed_for=100_000)

    assert alone.sizing is not None
    assert seeded.sizing is not None
    assert [seed.policies for seed in alone.sizing.seeds] == [25, 100]
    assert [seed.policies for seed in seeded.sizing.seeds] == [25, 100, 1_000]
    assert seeded.result is not None
    assert alone.result is not None
    assert seeded.result.equals(alone.result)


def test_the_projection_adds_the_process_s_start_up() -> None:
    seeds = (_seed(25, 9.0), _seed(100, 3.0), _seed(4_096, 43.0))
    without = project_book_seconds(_sizing(*seeds), 100_000)

    projected = project_book_seconds(_sizing(*seeds), 100_000, startup_seconds=2.5)

    assert projected.seconds is not None
    assert without.seconds is not None
    assert math.isclose(projected.seconds, without.seconds + 2.5)
    assert projected.startup_seconds == 2.5


def test_an_auto_run_says_how_long_it_loaded_before_its_trial_batches(
    tmp_path: Path,
) -> None:
    ran = run_model_in_batches(_book_of(tmp_path, 2_000), batch_size="auto")

    assert ran.sizing is not None
    assert ran.sizing.loading_seconds > 0.0
