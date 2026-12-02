# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

# ABOUTME: Tests for run_model_in_batches - a model run over its book a batch at a time.
# ABOUTME: A batched run answers with the whole-book run's values, types and row order.
"""A model run in batches gives what the run of the whole book gives."""

import itertools
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from textwrap import dedent

import polars as pl
import pytest
from polars.testing import assert_frame_equal

from gaspatchio import runner as runner_module
from gaspatchio.runner import (
    ModelRunConfig,
    ModelRunResult,
    run_model,
    run_model_in_batches,
)

_PROJECTION = """
    import datetime

    import polars as pl

    from gaspatchio.assumptions import Table


    def main(af):
        mortality = Table(
            name="batched_run_mortality",
            source=pl.DataFrame(
                {
                    "age": list(range(131)),
                    "rate": [0.001 + 0.0002 * age for age in range(131)],
                }
            ),
            dimensions={"age": "age"},
            value="rate",
        )
        af = af.projection.set(
            valuation_date=datetime.date(2025, 1, 1),
            until="maximum_age",
            until_value=100,
            issue_age_column="age",
            frequency="annual",
        )
        af.attained_age = af.age + af.month // 12
        af.mort_rate = mortality.lookup(age=af.attained_age)
        af.survival = af.mort_rate.projection.cumulative_survival()
        af.claims = af.sum_assured * af.mort_rate * af.survival
        return af
"""

_SHARE_OF_THE_BOOK = """
    def main(af):
        af.share = af.sum_assured / af.sum_assured.polars_native().sum()
        return af
"""

_DOUBLED = """
    def main(af):
        af.doubled_sum_assured = af.sum_assured * 2.0
        return af
"""

_OVER_SIXTY = """
    def main(af):
        af = af.filter(af.age > 60)
        af.doubled_sum_assured = af.sum_assured * 2.0
        return af
"""


def _book() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "policy_id": [1, 2, 3, 4, 5, 6, 7],
            "age": [30, 45, 52, 61, 38, 70, 85],
            "sum_assured": [
                100_000.0,
                250_000.0,
                80_000.0,
                120_000.0,
                300_000.0,
                50_000.0,
                75_000.0,
            ],
        }
    )


def _config(tmp_path: Path, model: str, book: pl.DataFrame) -> ModelRunConfig:
    (tmp_path / "model.py").write_text(dedent(model))
    book.write_parquet(tmp_path / "model-points.parquet")
    return ModelRunConfig(directory=tmp_path, mode="optimize")


def _values(run: ModelRunResult) -> pl.DataFrame:
    assert run.status == "success", run.error_message
    assert run.result is not None
    return run.result


def _assert_the_same_values(batched: ModelRunResult, whole: ModelRunResult) -> None:
    assert_frame_equal(
        _values(batched),
        _values(whole),
        check_dtypes=True,
        check_row_order=True,
        check_exact=True,
    )


@pytest.mark.parametrize("batch_size", [1, 2, 3, 7, "auto"])
def test_a_batched_run_gives_the_whole_book_values(
    tmp_path: Path, batch_size: int | str
) -> None:
    config = _config(tmp_path, _PROJECTION, _book())

    batched = run_model_in_batches(config, batch_size=batch_size)

    _assert_the_same_values(batched, run_model(config))
    assert batched.route is None
    assert batched.frame is not None


def test_a_read_across_rows_runs_the_whole_book_and_says_so(tmp_path: Path) -> None:
    config = _config(tmp_path, _SHARE_OF_THE_BOOK, _book())

    batched = run_model_in_batches(config, batch_size=2)

    _assert_the_same_values(batched, run_model(config))
    assert batched.route is not None
    assert batched.route.startswith(("The model reads across rows", "model.py:"))
    assert "so the 7-policy book ran as one batch" in batched.route


def test_a_book_smaller_than_one_batch_reads_across_rows_as_today(
    tmp_path: Path,
) -> None:
    config = _config(tmp_path, _SHARE_OF_THE_BOOK, _book())

    batched = run_model_in_batches(config, batch_size=50)

    _assert_the_same_values(batched, run_model(config))
    assert batched.route is None


def test_a_wide_unsigned_column_keeps_its_whole_book_type(tmp_path: Path) -> None:
    book = _book().with_columns(
        pl.Series("units", [1, 2, 3, 4, 5, 6, 2**63 + 5], dtype=pl.UInt64)
    )
    config = _config(tmp_path, _DOUBLED, book)

    batched = run_model_in_batches(config, batch_size=2)

    _assert_the_same_values(batched, run_model(config))
    assert _values(batched).schema["units"] == pl.UInt64


def test_a_batch_the_model_filters_to_nothing_keeps_the_schema(tmp_path: Path) -> None:
    config = _config(tmp_path, _OVER_SIXTY, _book())

    batched = run_model_in_batches(config, batch_size=2)

    _assert_the_same_values(batched, run_model(config))
    assert _values(batched)["policy_id"].to_list() == [4, 6, 7]


def test_auto_on_a_book_that_fits_says_nothing_of_a_read_across_rows(
    tmp_path: Path,
) -> None:
    # The seed that measures a policy's memory is not a batch the model's
    # values come from: a book auto would never cut runs as today, silently.
    config = _config(tmp_path, _SHARE_OF_THE_BOOK, _book())

    batched = run_model_in_batches(config, batch_size="auto")

    _assert_the_same_values(batched, run_model(config))
    assert batched.route is None


def test_a_delivered_run_hands_each_batch_over_and_holds_no_values(
    tmp_path: Path,
) -> None:
    """With ``deliver`` the runner hands each batch on in book order and keeps none."""
    config = _config(tmp_path, _PROJECTION, _book())
    handed: list[pl.DataFrame] = []

    def deliver(ran: ModelRunResult) -> None:
        assert ran.status == "success"
        assert ran.result is not None
        assert ran.frame is not None
        handed.append(ran.result)

    batched = run_model_in_batches(config, batch_size=3, deliver=deliver)

    assert batched.status == "success"
    assert batched.result is None
    assert [batch.height for batch in handed] == [2, 3, 2]
    assert_frame_equal(pl.concat(handed), _values(run_model(config)), check_exact=True)
    assert batched.frame is not None
    assert batched.cut is None


def test_a_whole_book_and_a_read_across_rows_are_delivered_too(tmp_path: Path) -> None:
    config = _config(tmp_path, _SHARE_OF_THE_BOOK, _book())
    handed: list[pl.DataFrame] = []

    whole = run_model_in_batches(
        config, batch_size=50, deliver=lambda ran: handed.append(_values(ran))
    )
    across = run_model_in_batches(
        config, batch_size=2, deliver=lambda ran: handed.append(_values(ran))
    )

    assert whole.result is None
    assert across.result is None
    assert [batch.height for batch in handed] == [7, 7]
    assert whole.route is None
    assert across.route is not None


def test_auto_says_how_it_cut_the_book_and_a_told_size_says_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from gaspatchio import runner

    config = _config(tmp_path, _PROJECTION, _book())
    monkeypatch.setattr(runner, "size_to_budget", lambda *_a, **_k: 3)

    auto = run_model_in_batches(config, batch_size="auto")
    told = run_model_in_batches(config, batch_size=3)

    _assert_the_same_values(auto, run_model(config))
    assert auto.cut == "Ran the 7-policy book in 3 batches of up to 3 policies."
    assert told.cut is None


def test_auto_that_cuts_nothing_says_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from gaspatchio import runner

    config = _config(tmp_path, _PROJECTION, _book())
    monkeypatch.setattr(runner, "size_to_budget", lambda *_a, **_k: 7)

    assert run_model_in_batches(config, batch_size="auto").cut is None


def test_the_seed_is_measured_by_the_route_the_batches_take(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The seed runs as a batch runs: the config's mode, the one execution path."""
    from gaspatchio import runner

    config = _config(tmp_path, _PROJECTION, _book()).model_copy(
        update={"mode": "debug"}
    )
    executed: list[tuple[int, str]] = []
    execute = runner._execute_model_run  # noqa: SLF001 -- the path under test

    def recorded(
        config: ModelRunConfig,
        data_lazy: pl.LazyFrame,
        model_func: object,
        *args: object,
        **kwargs: object,
    ) -> ModelRunResult:
        executed.append((data_lazy.select(pl.len()).collect().item(), config.mode))
        return execute(config, data_lazy, model_func, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(runner, "_execute_model_run", recorded)
    monkeypatch.setattr(runner, "size_to_budget", lambda *_a, **_k: 3)

    run_model_in_batches(config, batch_size="auto")

    # The seed first, one policy of seven, then the three batches, the
    # first a policy short of the second.
    assert executed == [(1, "debug"), (2, "debug"), (3, "debug"), (2, "debug")]


def test_the_writer_s_rows_in_flight_count_against_the_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from gaspatchio import runner
    from gaspatchio.engines.protocol import _BLOCK_BYTES

    config = _config(tmp_path, _PROJECTION, _book())
    asked: list[dict[str, object]] = []

    def sized(per_policy: int, n_policies: int, **kwargs: object) -> int:
        asked.append({"per_policy": per_policy, "n": n_policies, **kwargs})
        return 7

    monkeypatch.setattr(runner, "size_to_budget", sized)

    run_model_in_batches(config, batch_size="auto")

    assert len(asked) == 1
    assert asked[0]["n"] == 7
    # What the writer holds in flight, but never more than the whole book's
    # results: seven policies' results are a few kilobytes.
    reserved = asked[0]["reserved_bytes"]
    assert isinstance(reserved, int)
    assert 0 < reserved < (pl.thread_pool_size() + 4) * _BLOCK_BYTES
    assert reserved < 2**20


def test_auto_holds_no_batch_larger_than_its_ceiling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Small batches cost a run no time (measured: a 100,000-policy book at
    # 2,500 a batch ran as fast as whole), so auto keeps its batches small
    # even where the memory budget would allow the whole book.
    from gaspatchio import runner

    config = _config(tmp_path, _PROJECTION, _book())
    monkeypatch.setattr(runner, "size_to_budget", lambda *_a, **_k: 7)
    monkeypatch.setattr(runner, "AUTO_BATCH_CEILING", 2)

    auto = run_model_in_batches(config, batch_size="auto")

    _assert_the_same_values(auto, run_model(config))
    assert auto.cut == "Ran the 7-policy book in 4 batches of up to 2 policies."


def _a_book_of(n_policies: int) -> pl.DataFrame:
    return pl.DataFrame(
        {
            "policy_id": list(range(1, n_policies + 1)),
            "sum_assured": [1_000.0 * (i % 97 + 1) for i in range(n_policies)],
        }
    )


def _seeds_run(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Record the size of every seed the auto sizing runs."""
    from gaspatchio import runner

    seeds: list[int] = []
    execute = runner._execute_model_run  # noqa: SLF001 -- the path under test

    def recorded(
        config: ModelRunConfig,
        data_lazy: pl.LazyFrame,
        model_func: object,
        *args: object,
        **kwargs: object,
    ) -> ModelRunResult:
        if str(kwargs.get("described") or "").startswith("Seed"):
            seeds.append(data_lazy.select(pl.len()).collect().item())
        return execute(config, data_lazy, model_func, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(runner, "_execute_model_run", recorded)
    return seeds


def test_the_seed_is_spread_across_the_book(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A book sorted by issue date or policy number holds one kind of life at
    # its head: a seed of its first policies measures them, not the book.
    from gaspatchio import runner

    config = _config(tmp_path, _DOUBLED, _a_book_of(2_000))
    seen: list[list[int]] = []
    execute = runner._execute_model_run  # noqa: SLF001 -- the path under test

    def recorded(
        config: ModelRunConfig,
        data_lazy: pl.LazyFrame,
        model_func: object,
        *args: object,
        **kwargs: object,
    ) -> ModelRunResult:
        if str(kwargs.get("described") or "").startswith("Seed"):
            seen.append(data_lazy.collect()["policy_id"].to_list())
        return execute(config, data_lazy, model_func, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(runner, "_execute_model_run", recorded)
    monkeypatch.setattr(runner, "size_to_budget", lambda *_a, **_k: 150)

    auto = run_model_in_batches(config, batch_size="auto")

    assert [len(seed) for seed in seen] == [25, 100]
    for seed in seen:
        assert min(seed) == 1
        assert max(seed) > 1_900
    _assert_the_same_values(auto, run_model(config))


def test_the_writer_s_reservation_alone_never_refuses_a_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The reservation is what the results writer may hold in flight, and it
    # cannot hold more than the results: a 16-thread laptop reserved 1.3 GB
    # for a book whose results are a few kilobytes, and refused every run
    # with less than that to spare.
    from gaspatchio import runner
    from gaspatchio.scenarios import _auto_batch

    config = _config(tmp_path, _DOUBLED, _a_book_of(2_000))
    monkeypatch.setattr(_auto_batch, "memory_budget_bytes", lambda _f: 400 * 2**20)
    monkeypatch.setattr(runner, "_the_writer_s_rows_in_flight", lambda: 2**30)

    auto = run_model_in_batches(config, batch_size="auto")

    _assert_the_same_values(auto, run_model(config))


def test_auto_reads_its_budget_before_the_seed_holds_memory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A seed leaves memory resident -- its values, and pages the allocator
    # keeps. Read after it, the budget counts the seed against the batches
    # and can come to nothing: a 100,000-policy room model was refused as
    # "even batch_size=1 does not fit" that runs in batches of 2,500.
    import psutil

    from gaspatchio import runner
    from gaspatchio.scenarios import _memory

    config = _config(tmp_path, _PROJECTION, _book())
    seeded: list[bool] = []
    measure = runner._measure_peak  # noqa: SLF001 -- the path under test

    def measured(work: object, **kwargs: object) -> tuple[int, bool]:
        try:
            return measure(work, **kwargs)  # type: ignore[arg-type]
        finally:
            seeded.append(True)

    resident = _memory.current_base_rss
    everything = psutil.virtual_memory().total * 4
    monkeypatch.setattr(runner, "_measure_peak", measured)
    monkeypatch.setattr(
        _memory, "current_base_rss", lambda: everything if seeded else resident()
    )

    auto = run_model_in_batches(config, batch_size="auto")

    _assert_the_same_values(auto, run_model(config))


def test_auto_seeds_with_a_hundred_policies_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The seed is itself a batch held in memory: on a 100,000-policy book a
    # 4,096-policy seed killed two room models that run in batches of 440.
    from gaspatchio import runner

    config = _config(tmp_path, _DOUBLED, _a_book_of(2_000))
    seeds = _seeds_run(monkeypatch)
    monkeypatch.setattr(runner, "size_to_budget", lambda *_a, **_k: 150)

    auto = run_model_in_batches(config, batch_size="auto")

    assert seeds == [25, 100]
    _assert_the_same_values(auto, run_model(config))


def test_auto_grows_its_seed_while_the_budget_holds_the_next_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from gaspatchio import runner

    config = _config(tmp_path, _DOUBLED, _a_book_of(5_000))
    seeds = _seeds_run(monkeypatch)
    monkeypatch.setattr(runner, "size_to_budget", lambda *_a, **_k: 450)
    monkeypatch.setattr(runner, "_the_size_with_room", lambda *_a: 0)

    run_model_in_batches(config, batch_size="auto")

    # 25 and 100 first; 400 fits the 450 the budget holds; 1,600 would not.
    assert seeds == [25, 100, 400]


_A_SWEEP_THAT_MATERIALIZES = """
    import datetime


    def main(af):
        af = af.projection.set(
            valuation_date=datetime.date(2025, 1, 1),
            until="term_months",
            until_value=24,
            frequency="monthly",
        )
        af.q = 0.001 + af.month * 0.00001
        af.inforce = (1 - af.q).projection.cumulative_survival()
        for k in range(0, 24, 8):
            af[f"step_{k}"] = af.inforce * af.sum_assured
            af = af.materialize()
        return af
"""


def test_a_finished_batch_is_let_go_before_the_next_one_runs(
    tmp_path: Path,
) -> None:
    # A batch's frame sits in reference cycles, which only Python's cycle
    # collector frees, and it runs on a count of Python objects, not of the
    # memory a batch's values hold: a room model's run grew by a batch's
    # worth of memory a few batches at a time, to 15 GB over 40 batches.
    import gc
    import weakref

    config = _config(tmp_path, _A_SWEEP_THAT_MATERIALIZES, _a_book_of(12))
    frames: list[weakref.ref[object]] = []
    still_held: list[int] = []

    def delivered(ran: ModelRunResult) -> None:
        # The first batch's frame is kept on purpose: it states the model.
        still_held.extend(
            number
            for number, held in enumerate(frames[1:], start=2)
            if held() is not None
        )
        frames.append(weakref.ref(ran.frame))

    gc.collect()
    gc.disable()
    try:
        run_model_in_batches(config, batch_size=2, deliver=delivered)
    finally:
        gc.enable()

    assert len(frames) == 7
    assert still_held == []


def test_the_first_batch_s_frame_states_the_model_without_its_values(
    tmp_path: Path,
) -> None:
    # The first batch's frame is kept to state the model, and a collected
    # frame holds what its collect produced: kept whole, it held the first
    # batch's values for the rest of the run -- about 3 GB a batch beside
    # every later one, on a room model at 2,358 policies a batch.
    import gc
    import weakref

    config = _config(tmp_path, _PROJECTION, _book())
    first_values: list[weakref.ref[pl.DataFrame]] = []
    alive_at: list[int] = []

    def delivered(ran: ModelRunResult) -> None:
        assert ran.frame is not None
        if first_values and first_values[0]() is not None:
            alive_at.append(len(first_values))
        held = ran.frame._collected_values  # noqa: SLF001 -- what the frame keeps
        assert held is not None
        first_values.append(weakref.ref(held))

    gc.collect()
    gc.disable()
    try:
        batched = run_model_in_batches(config, batch_size=3, deliver=delivered)
    finally:
        gc.enable()

    assert len(first_values) == 3
    assert alive_at == []
    assert batched.frame is not None
    assert batched.frame.graph.fingerprint().startswith("sha256:")


@contextmanager
def _said_and_run(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """Record, in order, every warning logged and every batch the run starts."""
    from loguru import logger

    from gaspatchio import runner

    happened: list[str] = []
    execute = runner._execute_model_run  # noqa: SLF001 -- the path under test

    def recorded(
        config: ModelRunConfig,
        data_lazy: pl.LazyFrame,
        model_func: object,
        *args: object,
        **kwargs: object,
    ) -> ModelRunResult:
        described = str(kwargs.get("described") or "")
        if described.startswith("Batch"):
            happened.append(described)
        return execute(config, data_lazy, model_func, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(runner, "_execute_model_run", recorded)
    sink = logger.add(
        lambda message: happened.append(f"warning: {message.record['message']}"),
        level="WARNING",
    )
    try:
        yield happened
    finally:
        logger.remove(sink)


def _warnings(happened: list[str]) -> list[str]:
    return [line for line in happened if line.startswith("warning: ")]


def test_a_forced_size_the_budget_cannot_hold_is_warned_before_the_batches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A forced batch too large for the machine is killed by the kernel, and
    # a killed process says nothing: the one place a reason can be given is
    # before the first batch, from a seed's measure of what a policy costs.
    from gaspatchio.scenarios import _auto_batch

    config = _config(tmp_path, _DOUBLED, _a_book_of(2_000))
    seeds = _seeds_run(monkeypatch)
    monkeypatch.setattr(_auto_batch, "memory_budget_bytes", lambda *_a: 1)
    with _said_and_run(monkeypatch) as happened:
        forced = run_model_in_batches(config, batch_size=1_000)

    (warned,) = _warnings(happened)
    assert happened.index(warned) < happened.index("Batch 1 of 3")
    assert "1,000 policies a batch" in warned
    assert "may be killed" in warned
    assert "--batch-size auto" in warned
    assert seeds == [100]
    # The run goes ahead: the size is the caller's to force.
    _assert_the_same_values(forced, run_model(config))


def test_a_forced_size_the_budget_holds_runs_without_a_word(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(tmp_path, _DOUBLED, _a_book_of(2_000))
    seeds = _seeds_run(monkeypatch)
    with _said_and_run(monkeypatch) as happened:
        run_model_in_batches(config, batch_size=1_000)

    assert _warnings(happened) == []
    assert seeds == [100]


def test_a_forced_size_no_larger_than_a_seed_is_not_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A seed of a batch's own size is the first batch run twice: the estimate
    # would cost what it measures and say nothing the batch does not.
    config = _config(tmp_path, _DOUBLED, _a_book_of(2_000))
    seeds = _seeds_run(monkeypatch)

    run_model_in_batches(config, batch_size=100)

    assert seeds == []


# main() counts its own calls in a file beside the model.
_COUNTS_ITS_CALLS = """
    from pathlib import Path


    def main(af):
        with (Path(__file__).parent / "calls.txt").open("a") as calls:
            calls.write(".")
        af.doubled_sum_assured = af.sum_assured * 2.0
        return af
"""


def test_main_runs_once_a_batch_and_no_more(tmp_path: Path) -> None:
    # The check that every batch states one model costs nothing of its own:
    # the first batch holds one policy fewer than the next, so the two
    # counts differ without stating the model over a trial of the book.
    # A trial of nearly a batch made a heavy model at 10,000 policies, in
    # two batches, take half as long again.
    config = _config(tmp_path, _COUNTS_ITS_CALLS, _book())
    handed: list[pl.DataFrame] = []

    run_model_in_batches(
        config, batch_size=3, deliver=lambda ran: handed.append(_values(ran))
    )

    assert (tmp_path / "calls.txt").read_text() == "." * len(handed)
    assert [batch.height for batch in handed] == [2, 3, 2]
    assert_frame_equal(pl.concat(handed), _values(run_model(config)), check_exact=True)


_A_COUNT_OF_THE_ROWS_IT_IS_HANDED = """
    def main(af):
        n = af.collect().height
        af.expense_pp = af.sum_assured * 0.0 + 14_000.0 / n
        return af
"""


@pytest.mark.parametrize("batch_size", [2, 3, 4, 6])
def test_a_plain_callable_is_handed_the_whole_book_once_where_the_count_matters(
    tmp_path: Path, batch_size: int
) -> None:
    # A plain callable cannot be told to forget a batch, so the first batch
    # is held until the second shows the model is the same over both.
    config = _config(tmp_path, _A_COUNT_OF_THE_ROWS_IT_IS_HANDED, _book())
    handed: list[pl.DataFrame] = []

    ran = run_model_in_batches(
        config, batch_size=batch_size, deliver=lambda r: handed.append(_values(r))
    )

    assert ran.route is not None
    assert "ran as one batch" in ran.route
    assert [batch.height for batch in handed] == [7]
    assert handed[0]["expense_pp"].unique().to_list() == [2_000.0]


# The oldest life among the rows it is handed decides a figure: a figure of
# the batch, which differs between batches of the same count.
_THE_OLDEST_LIFE_IT_IS_HANDED = """
    def main(af):
        oldest = af.collect()["age"].max()
        af.loading = af.sum_assured * 0.0 + (1.0 if oldest > 60 else 0.0)
        return af
"""


def test_a_batch_that_states_another_model_is_named_by_its_place_in_the_book(
    tmp_path: Path,
) -> None:
    # Batches 1 and 2 (ages 30; 45, 52) state one model, batch 3 (61, 38)
    # another. The counts are not the cause, and the route must not say so.
    config = _config(tmp_path, _THE_OLDEST_LIFE_IT_IS_HANDED, _book())

    ran = run_model_in_batches(config, batch_size=2)

    assert ran.route is not None
    route = " ".join(ran.route.split())
    assert "batch 3 of the book (2 policies)" in route
    assert "batch 1 (1 policy)" in route
    assert "so the 7-policy book ran as one batch" in route


def test_no_batch_is_a_stray_few_policies_at_the_end() -> None:
    # 100,000 policies at up to 5,000 a batch once ran 4,999, nineteen of
    # 5,000 and then one policy alone; three room models gave that policy
    # bits a whole-book run does not. The book is spread evenly instead.
    from gaspatchio.runner import _the_batches

    counts = [count for _, count in _the_batches(100_000, 5_000)]

    assert sum(counts) == 100_000
    assert max(counts) <= 5_000
    assert max(counts) - min(counts) <= 1
    assert counts[0] != counts[1]


def test_the_batches_cover_the_book_in_order_evenly() -> None:
    from gaspatchio.runner import _the_batches

    for n_policies in range(2, 90):
        for size in range(2, n_policies):
            spans = _the_batches(n_policies, size)
            counts = [count for _, count in spans]
            assert [start for start, _ in spans] == [
                sum(counts[:i]) for i in range(len(counts))
            ], (n_policies, size)
            assert sum(counts) == n_policies, (n_policies, size)
            assert max(counts) <= size, (n_policies, size)
            assert max(counts) - min(counts) <= 2, (n_policies, size)
            # The first two batches hold different counts, so a model that
            # takes a figure from the count of its rows shows it by batch 2,
            # in as few batches as that leaves: one more than the size
            # needs only where every batch would hold the size exactly.
            assert counts[0] != counts[1], (n_policies, size)
            fewest = -(-n_policies // size)
            exact = n_policies == fewest * size
            assert len(counts) == fewest + exact, (n_policies, size)


def test_a_told_size_takes_no_batch_more_than_it_must() -> None:
    # 100,000 policies told 25,000 or 20,001 a batch ran as six of 16,667,
    # where five held each, a pass of the model's fixed time more.
    from gaspatchio.runner import _the_batches

    def counts(size: int) -> list[int]:
        return [count for _, count in _the_batches(100_000, size)]

    assert counts(25_000) == [19_999, 20_001, 20_000, 20_000, 20_000]
    assert counts(20_001) == [19_999, 20_001, 20_000, 20_000, 20_000]
    assert len(counts(20_000)) == 6


_MIB = 2**20


def _a_seed(
    policies: int,
    peak_mib: float,
    seconds: float,
    result_kib: int = 1,
    *,
    exact: bool = False,
) -> runner_module._Seed:
    return runner_module._Seed(  # noqa: SLF001 -- the sizer's own record
        policies=policies,
        peak_bytes=int(peak_mib * _MIB),
        result_bytes=policies * result_kib * 1024,
        seconds=seconds,
        exact=exact,
    )


def test_a_run_s_fixed_memory_is_not_charged_to_the_seed_s_policies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Two room models hold about 4 GB whatever their batch, and 0.08 MB a
    # policy. Charged to a seed of 100 that is 40 MB a policy, and the book
    # ran in batches of about 150: 680 batches, past 90 minutes, where the
    # whole book took 20 s. Two seed sizes tell the two costs apart.
    from gaspatchio import runner

    monkeypatch.setattr(runner, "_the_writer_s_rows_in_flight", lambda: 0)
    seeds = [
        _a_seed(1_024, 4_096 + 1_024 * 0.08, 6.0 + 1_024 * 1e-5),
        _a_seed(4_096, 4_096 + 4_096 * 0.08, 6.0 + 4_096 * 1e-5),
    ]

    size = runner._a_batch_size_for(seeds, n_policies=100_000, budget=8 * 2**30)  # noqa: SLF001

    assert size > 10_000


def test_a_batch_s_fixed_time_is_not_paid_for_every_few_thousand_policies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A room model ran 100,000 policies in 5.6 s whole and in 54.6 s in 21
    # batches of 5,000: about 2.5 s a batch whatever its size. Where memory
    # holds the book, a batch's fixed time is not paid twenty times over.
    from gaspatchio import runner

    monkeypatch.setattr(runner, "_the_writer_s_rows_in_flight", lambda: 0)
    seeds = [
        _a_seed(1_024, 1_024 * 0.04, 2.5 + 1_024 * 3e-5),
        _a_seed(4_096, 4_096 * 0.04, 2.5 + 4_096 * 3e-5),
    ]

    size = runner._a_batch_size_for(seeds, n_policies=100_000, budget=64 * 2**30)  # noqa: SLF001

    # Past the ceiling, but no further than the seed growth trusts a fit:
    # four times the largest seed measured.
    assert size == 4 * 4_096


def test_a_model_with_no_fixed_time_keeps_its_batches_small(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from gaspatchio import runner

    monkeypatch.setattr(runner, "_the_writer_s_rows_in_flight", lambda: 0)
    seeds = [_a_seed(25, 25 * 0.04, 25e-4), _a_seed(100, 100 * 0.04, 100e-4)]

    size = runner._a_batch_size_for(seeds, n_policies=100_000, budget=64 * 2**30)  # noqa: SLF001

    assert size == runner.AUTO_BATCH_CEILING


def test_a_noisy_seed_never_prices_a_policy_below_its_results() -> None:
    # A larger seed that happened to peak lower says nothing of a policy's
    # cost; what its results hold is the floor.
    from gaspatchio import runner

    cost = runner._the_cost_of_a_batch(  # noqa: SLF001
        [_a_seed(25, 300.0, 1.0, result_kib=4), _a_seed(100, 200.0, 1.0, result_kib=4)]
    )

    assert cost.per_policy == 4 * 1024
    assert cost.fixed_bytes <= 300 * _MIB


def test_auto_names_the_largest_batch_it_ran(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Spread evenly, seven policies at up to five a batch run as 3 and 4:
    # the line names the four the run held, not the five it was allowed.
    from gaspatchio import runner

    config = _config(tmp_path, _PROJECTION, _book())
    monkeypatch.setattr(runner, "size_to_budget", lambda *_a, **_k: 5)

    auto = run_model_in_batches(config, batch_size="auto")

    assert auto.cut == "Ran the 7-policy book in 2 batches of up to 4 policies."


def test_the_fixed_memory_is_reserved_with_the_margin_a_policy_has(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A seed's peak is sampled, and a sample can miss the top of it: the
    # memory a model holds whatever its rows is no surer than a policy's.
    from gaspatchio import runner
    from gaspatchio.scenarios import _memory

    monkeypatch.setattr(runner, "_the_writer_s_rows_in_flight", lambda: 0)
    margin = _memory.DEFAULTS.safety_margin
    fixed, per_policy, budget = 2 * 2**30, 100 * 1024, 4 * 2**30
    seeds = [
        _a_seed(1_024, (fixed + 1_024 * per_policy) / _MIB, 2.5 + 1_024 * 3e-5),
        _a_seed(4_096, (fixed + 4_096 * per_policy) / _MIB, 2.5 + 4_096 * 3e-5),
    ]

    size = runner._a_batch_size_for(seeds, n_policies=100_000, budget=budget)  # noqa: SLF001

    assert size <= (budget - margin * fixed) / (margin * per_policy)
    assert size > 0.95 * (budget - margin * fixed) / (margin * per_policy)


def test_a_forced_size_is_priced_by_one_seed_charged_to_its_policies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Two seeds 75 policies apart price a policy from a difference a missed
    # sample can wipe out, and the warning would then stay silent before a
    # batch the kernel kills. One seed charged whole to its policies can
    # only overstate a batch: a warning too many, never one too few.
    config = _config(tmp_path, _DOUBLED, _a_book_of(2_000))
    seeds = _seeds_run(monkeypatch)

    run_model_in_batches(config, batch_size=500)

    assert seeds == [100]


def test_a_fit_drawn_through_exact_peaks_is_trusted_to_the_whole_book(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The fit stops at four times the largest seed because a sampled peak can
    # miss the top of a spike. A peak the kernel kept misses nothing, so a
    # batch's fixed time is paid once where memory holds the whole book.
    from gaspatchio import runner

    monkeypatch.setattr(runner, "_the_writer_s_rows_in_flight", lambda: 0)
    seeds = [
        _a_seed(1_024, 1_024 * 0.04, 2.5 + 1_024 * 3e-5, exact=True),
        _a_seed(4_096, 4_096 * 0.04, 2.5 + 4_096 * 3e-5, exact=True),
    ]

    size = runner._a_batch_size_for(seeds, n_policies=100_000, budget=64 * 2**30)  # noqa: SLF001

    assert size == 100_000


def _auto_on_seeds(  # noqa: PLR0913 -- the line the seeds are priced on
    monkeypatch: pytest.MonkeyPatch,
    n_policies: int,
    *,
    fixed_mib: float,
    per_policy_kib: float,
    exact: bool,
    budget: int = 4 * 2**30,
    result_kib: int = 1,
    first_high_mib: float = 0.0,
) -> tuple[list[int], int]:
    """Run the auto sizing on seeds priced by a line, and return them and its size.

    Every pass costs the model 10 s whatever its rows, as a room model's did.
    """
    from gaspatchio import runner
    from gaspatchio.scenarios import _auto_batch

    run: list[int] = []

    def a_seed(
        _config: object,
        _book: object,
        _model: object,
        size: int,
        _resident: int,
        *,
        rehearse: object = None,
    ) -> runner_module._Seed:
        del rehearse
        run.append(size)
        high = first_high_mib if not run[:-1] else 0.0
        return _a_seed(
            size,
            fixed_mib + size * per_policy_kib / 1024 + high,
            10.0,
            result_kib,
            exact=exact,
        )

    monkeypatch.setattr(runner, "_a_seed", a_seed)
    monkeypatch.setattr(runner, "_the_writer_s_rows_in_flight", lambda: 0)
    monkeypatch.setattr(_auto_batch, "memory_budget_bytes", lambda _f: budget)
    book = pl.DataFrame({"policy_id": range(n_policies)})
    size = runner._auto_batch_size(None, book, None)  # type: ignore[arg-type]  # noqa: SLF001
    return run, size


def test_a_book_with_room_to_spare_runs_whole_after_two_seeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A model that takes 1.8 s a call whatever its rows ran 10,000 policies
    # in 3.0 s whole and in 15.8 s as four seeds and three batches. Where
    # the book would fit at four times what a policy was measured to cost,
    # no larger seed can change the answer.
    seeds, size = _auto_on_seeds(
        monkeypatch, 10_000, fixed_mib=200, per_policy_kib=60, exact=True
    )

    assert seeds == [25, 100]
    assert size == 10_000


def test_a_seed_grows_straight_to_the_largest_where_it_has_room(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1.4 GB whatever the rows and 150 KB a policy: the book fits as the
    # line prices it but not at four times its policies' cost, so the line
    # is checked once, by the largest seed, and the book then runs whole.
    seeds, size = _auto_on_seeds(
        monkeypatch, 10_000, fixed_mib=1_400, per_policy_kib=150, exact=True
    )

    assert seeds == [25, 100, 1_000]
    assert size == 10_000


def test_sampled_peaks_keep_the_seeds_and_the_fit_they_had(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seeds, size = _auto_on_seeds(
        monkeypatch, 10_000, fixed_mib=200, per_policy_kib=60, exact=False
    )

    assert seeds == [25, 100, 400, 1_000]
    assert size == runner_module.AUTO_BATCH_CEILING


def test_a_size_auto_chose_takes_no_extra_batch_where_the_book_divides() -> None:
    # 10,000 policies at up to 5,000 a batch ran as three, a third pass of
    # the model's fixed time, so that the first two batches differ in count.
    # A size auto chose is an estimate: one policy over it costs nothing.
    from gaspatchio.runner import _the_batches

    counts = [count for _, count in _the_batches(10_000, 5_000, firm=False)]

    assert counts == [4_999, 5_001]


def test_a_size_auto_chose_spreads_the_book_as_a_told_one_does() -> None:
    from gaspatchio.runner import _the_batches

    for n_policies in range(2, 90):
        for size in range(2, n_policies):
            counts = [c for _, c in _the_batches(n_policies, size, firm=False)]
            assert sum(counts) == n_policies, (n_policies, size)
            assert max(counts) <= size + 1, (n_policies, size)
            assert len(counts) == -(-n_policies // size), (n_policies, size)
            assert counts[0] != counts[1], (n_policies, size)


def test_a_first_seed_that_peaked_high_does_not_send_the_whole_book(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 2 GB whatever the rows, 400 KB a policy, 40 KB of it results. The first
    # call of main() peaked 30 MB high, so the 75 policies between the first
    # two seeds priced at the results alone: four times that was room for
    # the whole book, which needs about 6 GB of a 5 GB budget. A line that
    # rises no more than its results tell is no line to trust, and the
    # seeds grow as they did.
    budget = 5 * 2**30
    clean = _auto_on_seeds(
        monkeypatch,
        10_000,
        fixed_mib=2_048,
        per_policy_kib=400,
        exact=True,
        budget=budget,
        result_kib=40,
    )
    noisy = _auto_on_seeds(
        monkeypatch,
        10_000,
        fixed_mib=2_048,
        per_policy_kib=400,
        exact=True,
        budget=budget,
        result_kib=40,
        first_high_mib=30,
    )

    assert noisy[1] < 10_000
    assert noisy[1] == clean[1]
    assert noisy[0] == [25, 100, 400, 1_000]


def _a_line_with_a_noisy_seed_at(
    noisy_at: int, noise_mib: float
) -> Callable[[int], float]:
    """Peaks on a line, 300 MB and 1.2 MB a policy, one seed's peak off by noise."""

    def peaks_mib(size: int) -> float:
        return 300 + size * 1_200 / 1_024 + (noise_mib if size == noisy_at else 0.0)

    return peaks_mib


def test_no_seed_runs_less_than_twice_the_size_of_the_last(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Two seeds almost the same size draw a line through one or two
    # policies' worth of memory, which a peak's noise outweighs. In the
    # grade's repeats one model ran seeds of 4,095 and
    # then 4,096, the largest a seed may be, and priced a policy at
    # 57,520 KB against 165.5 KB from the seeds before; it ran 97 batches of
    # 104 policies, 10.1 s against about 1 s. Seeds grow fourfold, so a seed
    # less than twice the last is only ever the largest one, cut short.
    for budget_gib in (8, 16, 20, 24):
        seeds, _ = _auto_on_recorded_peaks(
            monkeypatch,
            _a_line_with_a_noisy_seed_at(0, 0.0),
            result_kib=20,
            budget=budget_gib * 2**30,
            n_policies=100_000,
        )
        for smaller, larger in itertools.pairwise(seeds):
            assert larger >= 2 * smaller, (budget_gib, seeds)


def test_a_seed_almost_the_last_one_s_size_does_not_price_the_batches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 56 MB of noise on a seed of 4,096 after one of 3,968: 128 policies
    # carry it, as 448 KB more a policy, and the line through the two clips
    # what the run takes whatever its rows to nothing. The seeds before it
    # price the batches as they would without the noise.
    budget = 24 * 2**30
    clean = _auto_on_recorded_peaks(
        monkeypatch,
        _a_line_with_a_noisy_seed_at(0, 0.0),
        result_kib=20,
        budget=budget,
        n_policies=100_000,
    )
    noisy = _auto_on_recorded_peaks(
        monkeypatch,
        _a_line_with_a_noisy_seed_at(4_096, 56.0),
        result_kib=20,
        budget=budget,
        n_policies=100_000,
    )

    assert noisy[0] == [25, 100, 3_968]
    assert noisy[1] == clean[1]
    peaks = _a_line_with_a_noisy_seed_at(4_096, 56.0)
    last_two = [_a_seed(size, peaks(size), 1.0, 20, exact=True) for size in noisy[0]]
    cost = runner_module._the_cost_of_a_batch(last_two)  # noqa: SLF001
    assert cost.fixed_bytes > 250 * _MIB


# Three runs of one room model (capital-regimes-r6 m0, 10,000 policies) on
# one build, as the sizer logged them: each seed's exact peak over the
# baseline, in MiB, and 143.3 KiB of results a policy.
_ONE_MODEL_THREE_RUNS = (
    {25: 2_878.1, 100: 2_889.4, 1_000: 3_011.6},
    {25: 2_879.8, 100: 2_891.9, 1_000: 3_012.4},
    {25: 2_879.8, 100: 2_891.3, 1_000: 3_017.0},
)


def _auto_on_recorded_peaks(
    monkeypatch: pytest.MonkeyPatch,
    peaks_mib: Callable[[int], float],
    *,
    result_kib: float,
    budget: int,
    n_policies: int = 10_000,
) -> tuple[list[int], int]:
    """Run the auto sizing on seeds that peak as ``peaks_mib`` says.

    Each takes 10.8 s a pass and 0.3 ms a policy, as a room model did.
    """
    from gaspatchio import runner
    from gaspatchio.scenarios import _auto_batch

    run: list[int] = []

    def a_seed(
        _config: object,
        _book: object,
        _model: object,
        size: int,
        _resident: int,
        *,
        rehearse: object = None,
    ) -> runner_module._Seed:
        del rehearse
        run.append(size)
        return runner_module._Seed(  # noqa: SLF001 -- the sizer's own record
            policies=size,
            peak_bytes=int(peaks_mib(size) * _MIB),
            result_bytes=int(size * result_kib * 1024),
            seconds=10.8 + size * 3e-4,
            exact=True,
        )

    monkeypatch.setattr(runner, "_a_seed", a_seed)
    monkeypatch.setattr(runner, "_the_writer_s_rows_in_flight", lambda: 0)
    monkeypatch.setattr(_auto_batch, "memory_budget_bytes", lambda _f: budget)
    book = pl.DataFrame({"policy_id": range(n_policies)})
    size = runner._auto_batch_size(None, book, None)  # type: ignore[arg-type]  # noqa: SLF001
    return run, size


def test_a_line_past_the_first_call_is_trusted_where_its_peaks_are_exact(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A model whose memory is mostly its results rose 122, 121 and 126 MB
    # from 100 policies to 1,000, against 126 MB of results: under them, so
    # the line was not trusted past 4,000 and the book ran as two batches
    # where memory held it whole, a pass of 12 s more. Only the first call
    # of main() can peak high on what it does once; a line between later
    # seeds is as good as its peaks.
    for peaks in _ONE_MODEL_THREE_RUNS:
        seeds, size = _auto_on_recorded_peaks(
            monkeypatch, peaks.__getitem__, result_kib=143.3, budget=int(7.5 * 2**30)
        )

        assert seeds == [25, 100, 1_000]
        assert size == 10_000


def test_a_later_line_held_flat_by_the_first_call_s_memory_is_not_trusted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A seed's peak is taken over the memory resident before the first seed,
    # so 200 MB the first call held and had not yet given back is a floor
    # under the next two seeds' peaks as well. 2 GB whatever the rows and
    # 400 KB a policy, 1 KB of it results: the 25, 100 and 400-policy seeds
    # all peak at 2,258 MB, a line that sees nothing of its policies, and a
    # policy priced at its results is room for 100,000 that need 41 GB of 5.
    def peak(size: int) -> float:
        return max(2_048 + size * 400 / 1024, 2_048 + 25 * 400 / 1024 + 200)

    _, size = _auto_on_recorded_peaks(
        monkeypatch, peak, result_kib=1, budget=5 * 2**30, n_policies=100_000
    )

    assert (2_048 + size * 400 / 1024) * _MIB <= 5 * 2**30


def test_a_peak_measured_inside_another_leaves_the_outer_record_whole() -> None:
    # A model whose main() runs a scenario fold measures inside a seed. Were
    # the inner measurement to reset the kernel's record, the seed would read
    # only what followed it, and call that exact.
    from gaspatchio.scenarios._batch import _measure_peak

    resets: list[int] = []

    def reset() -> bool:
        resets.append(1)
        return True

    def inner() -> None:
        _measure_peak(
            lambda: None,
            rss_reader=lambda: 1,
            interval=10.0,
            reset_high_water=reset,
            read_high_water=lambda: 1,
        )

    _measure_peak(
        inner,
        rss_reader=lambda: 1,
        interval=10.0,
        reset_high_water=reset,
        read_high_water=lambda: 1,
    )

    assert resets == [1]


def test_each_batch_says_how_long_what_follows_it_took(tmp_path: Path) -> None:
    # A room model's batches of 20,000 took 5.4 s each and then 13.3 s
    # before the next began, against 2.4 s after batches of 14,286, and the
    # log could not say whether checking the model, the write, letting the
    # frame go or the collection took it. Each batch says all four.
    from loguru import logger

    config = _config(tmp_path, _DOUBLED, _a_book_of(7))
    said: list[str] = []
    handler = logger.add(said.append, level="DEBUG", format="{message}")
    try:
        run_model_in_batches(config, batch_size=3, deliver=lambda _ran: None)
    finally:
        logger.remove(handler)

    after = [line for line in said if " then took " in line]
    assert [line.split(":", 1)[0] for line in after] == [
        "Batch 1 of 3",
        "Batch 2 of 3",
        "Batch 3 of 3",
    ]
    for line in after:
        assert "s to digest the model it states" in line
        assert "s to hand on results" in line
        assert "s to clear the first batch's frame" in line
        assert "s to collect this batch's frame and values" in line


def test_auto_on_a_book_that_divides_exactly_runs_and_records_what_it_ran(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from gaspatchio import runner

    config = _config(tmp_path, _DOUBLED, _a_book_of(10))
    monkeypatch.setattr(runner, "size_to_budget", lambda *_a, **_k: 5)

    auto = run_model_in_batches(config, batch_size="auto")

    assert auto.cut == "Ran the 10-policy book in 2 batches of up to 6 policies."
    assert auto.batch_size == 6
    _assert_the_same_values(auto, run_model(config))


def test_the_sizer_says_what_each_seed_peaked_at_and_which_rule_chose(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A room model took three passes in one run and four in the next on one
    # build, and the log said neither what the seeds peaked at nor which
    # rule took the extra seed. Each step of the sizing says both.
    from loguru import logger

    said: list[str] = []
    handler = logger.add(said.append, level="DEBUG", format="{message}")
    try:
        _auto_on_seeds(
            monkeypatch, 10_000, fixed_mib=1_400, per_policy_kib=150, exact=True
        )
    finally:
        logger.remove(handler)

    steps = [line for line in said if line.startswith("Sizing from seeds")]
    assert len(steps) == 2
    first, last = steps
    assert "of 25 and 100 policies" in first
    assert "exact peaks" in first
    assert "trusted to the whole book" in first
    assert "next, a seed of 1,000" in first
    assert "of 100 and 1,000 policies" in last
    assert "the whole book" in last.rsplit(":", 1)[-1]


class _Rehearsed:
    """A delivery that records what it was handed and what it rehearsed."""

    def __init__(self, seconds: float = 0.0) -> None:
        self.seconds = seconds
        self.rehearsed: list[int] = []
        self.delivered: list[int] = []

    def open(self, frame: object) -> None:
        del frame

    def __call__(self, ran: ModelRunResult) -> None:
        self.delivered.append(_values(ran).height)

    def restart(self) -> None:
        self.delivered.clear()

    def rehearse(self, rows: pl.DataFrame) -> None:
        self.rehearsed.append(rows.height)
        time.sleep(self.seconds)


def test_an_auto_run_rehearses_each_seed_and_delivers_none_of_them(
    tmp_path: Path,
) -> None:
    # A seed's values are not the book's, so they are never handed on; what
    # handing them on would cost is rehearsed, so the time rule sees it.
    config = _config(tmp_path, _DOUBLED, _a_book_of(1_000))
    delivery = _Rehearsed()

    run_model_in_batches(config, batch_size="auto", deliver=delivery)

    assert delivery.rehearsed == [25, 100]
    assert sum(delivery.delivered) == 1_000


def test_a_seed_is_timed_over_its_whole_cycle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A room model's seeds said 0.4 s a batch whatever its rows, while each
    # real batch then took 2.4 s more to hand its results on: the time rule
    # sized batches against a cost it never saw. A seed's time now runs from
    # the model's run to the collection after its rehearsal.
    from gaspatchio import runner

    seconds: list[float] = []
    pricing = runner._the_cost_of_a_batch  # noqa: SLF001 -- the sizer under test

    def priced(seeds: list[runner_module._Seed]) -> runner_module._BatchCost:
        seconds[:] = [seed.seconds for seed in seeds]
        return pricing(seeds)

    monkeypatch.setattr(runner, "_the_cost_of_a_batch", priced)
    config = _config(tmp_path, _DOUBLED, _a_book_of(1_000))

    run_model_in_batches(config, batch_size="auto", deliver=_Rehearsed(0.3))

    assert len(seconds) == 2  # the two seeds
    assert min(seconds) >= 0.3


def test_a_seed_s_rehearsal_out_of_memory_is_not_swallowed(
    tmp_path: Path,
) -> None:
    # A rehearsal that raises is a measurement that failed, and the real
    # batch meets it again -- except running out of memory, which is the
    # thing the sizer is there to see.
    class OutOfMemory(_Rehearsed):
        def rehearse(self, rows: pl.DataFrame) -> None:
            del rows
            raise MemoryError

    config = _config(tmp_path, _DOUBLED, _a_book_of(1_000))

    with pytest.raises(MemoryError):
        run_model_in_batches(config, batch_size="auto", deliver=OutOfMemory())


# --- GSP-267: a batch that peaks over the budget shrinks the ones after it ----


def _a_run_cut_in_threes(
    monkeypatch: pytest.MonkeyPatch,
    peaks: list[int],
    *,
    held: list[int] | None = None,
) -> tuple[list[int], list[int]]:
    """Cut the 7-policy book in threes under a 100 MB budget, batches peaking as told.

    Each measured stretch -- a batch's run, then its hand-on -- is given the
    next peak in ``peaks`` (the last repeats); ``held`` is the memory held
    beside each batch before it runs. Returns the heights the delivery was
    handed and the peaks asked for.
    """
    from gaspatchio import runner
    from gaspatchio.scenarios import _auto_batch

    monkeypatch.setattr(runner, "size_to_budget", lambda *_a, **_k: 3)
    monkeypatch.setattr(_auto_batch, "memory_budget_bytes", lambda _f: 100 * 2**20)
    asked: list[int] = []
    carried = iter(held or [])

    def peaked(work: Callable[[], object], resident: int) -> tuple[object, int]:
        del resident
        done = work()
        asked.append(len(asked))
        return done, peaks[min(len(asked) - 1, len(peaks) - 1)]

    monkeypatch.setattr(runner, "_the_batch_s_peak", peaked)
    monkeypatch.setattr(runner, "_held_beside", lambda _resident: next(carried, 0))
    return [], asked


def test_a_batch_over_the_budget_shrinks_the_batches_after_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The same model at the same batch size peaked 6.6 to 9.0 GB from run to
    # run: the margin cannot cover every draw, so the run corrects after the
    # batch that went over, and an overrun is one batch, not every one.
    config = _config(tmp_path, _PROJECTION, _book())
    heights, _ = _a_run_cut_in_threes(monkeypatch, [300 * 2**20, 10 * 2**20])

    auto = run_model_in_batches(
        config, batch_size="auto", deliver=lambda ran: heights.append(ran.result.height)
    )

    # 7 policies in threes are 2, 3 and 2; the first batch peaked at three
    # times the budget, so the five left run one at a time.
    assert heights == [2, 1, 1, 1, 1, 1]
    assert auto.cut == "Ran the 7-policy book in 6 batches of up to 2 policies."


def test_a_shrunk_run_gives_the_whole_book_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(tmp_path, _PROJECTION, _book())
    _a_run_cut_in_threes(monkeypatch, [300 * 2**20, 10 * 2**20])

    auto = run_model_in_batches(config, batch_size="auto")

    _assert_the_same_values(auto, run_model(config))


def test_batches_inside_the_budget_keep_their_size(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(tmp_path, _PROJECTION, _book())
    heights, asked = _a_run_cut_in_threes(monkeypatch, [10 * 2**20])

    auto = run_model_in_batches(
        config, batch_size="auto", deliver=lambda ran: heights.append(ran.result.height)
    )

    assert heights == [2, 3, 2]
    assert len(asked) == 6  # each batch's run and its hand-on
    assert auto.cut == "Ran the 7-policy book in 3 batches of up to 3 policies."


def test_a_told_batch_size_is_not_measured_or_shrunk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A size the user stated is the user's: the run keeps it.
    config = _config(tmp_path, _PROJECTION, _book())
    heights, asked = _a_run_cut_in_threes(monkeypatch, [300 * 2**20])

    run_model_in_batches(
        config, batch_size=3, deliver=lambda ran: heights.append(ran.result.height)
    )

    assert heights == [2, 3, 2]
    assert asked == []


def test_the_predicted_peak_counts_the_fixed_part_and_the_writer() -> None:
    from gaspatchio.runner import _BatchCost, _the_peak_predicted

    cost = _BatchCost(
        fixed_bytes=595 * 2**20,
        per_policy=1_211 * 2**10,
        result_per_policy=844 * 2**10,
        fixed_seconds=0.1,
        seconds_per_policy=0.002,
    )

    predicted = _the_peak_predicted(cost, 4_445, writer_bytes=64 * 2**20)

    assert predicted == 595 * 2**20 + 64 * 2**20 + 4_445 * 1_211 * 2**10


def test_memory_held_from_earlier_batches_does_not_shrink_the_rest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A run that keeps every batch's values -- no delivery, or a results
    # file that must see every batch to name a column's type -- carries them
    # into each later batch's peak. Smaller batches cannot free that: the
    # reviewer saw a 3,000-policy book fall from 10 batches to 433. A batch
    # whose own part fits is not shrunk for what was kept.
    config = _config(tmp_path, _PROJECTION, _book())
    heights, _ = _a_run_cut_in_threes(
        monkeypatch,
        # Batch 1 runs at 10 MB with nothing held; batches 2 and 3 at 105 MB,
        # 95 of it held from batch 1: over the 100 MB budget, but not
        # their own doing.
        [10 * 2**20, 10 * 2**20, 105 * 2**20],
        held=[0, 95 * 2**20, 95 * 2**20],
    )

    run_model_in_batches(
        config, batch_size="auto", deliver=lambda ran: heights.append(ran.result.height)
    )

    assert heights == [2, 3, 2]


def test_a_batch_over_for_its_own_part_shrinks_beside_what_is_held(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 50 MB held, and a 3-policy batch's own part 60 MB: over the 100 MB
    # budget. The rest are sized to the 50 MB left, not to the whole 100.
    config = _config(tmp_path, _PROJECTION, _book())
    heights, _ = _a_run_cut_in_threes(
        monkeypatch,
        # Peaks are over the memory resident before the seeds: 50 held, and
        # the batch's own 60, is 110.
        [110 * 2**20, 10 * 2**20],
        held=[50 * 2**20] * 7,
    )

    run_model_in_batches(
        config, batch_size="auto", deliver=lambda ran: heights.append(ran.result.height)
    )

    # Batch 1 (2 policies) peaked at 110 MB with 50 held: its own 60 MB for
    # 2 policies leaves room for floor(2 * 50 / (60 * 1.3)) = 1 a batch.
    assert heights == [2, 1, 1, 1, 1, 1]


def test_handing_a_batch_on_is_measured_with_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The seeds were sized with handing their rows on -- a grade compares
    # them, a results file writes them -- so a batch's peak counts it too.
    config = _config(tmp_path, _PROJECTION, _book())
    handing: list[bool] = []
    heights: list[int] = []

    def deliver(ran: ModelRunResult) -> None:
        handing.append(True)
        heights.append(ran.result.height)

    from gaspatchio import runner
    from gaspatchio.scenarios import _auto_batch

    monkeypatch.setattr(runner, "size_to_budget", lambda *_a, **_k: 3)
    monkeypatch.setattr(_auto_batch, "memory_budget_bytes", lambda _f: 100 * 2**20)
    monkeypatch.setattr(runner, "_held_beside", lambda _resident: 0)

    def peaked(work: Callable[[], object], resident: int) -> tuple[object, int]:
        del resident
        before = len(handing)
        done = work()
        return done, (300 if len(handing) > before else 10) * 2**20

    monkeypatch.setattr(runner, "_the_batch_s_peak", peaked)

    run_model_in_batches(config, batch_size="auto", deliver=deliver)

    # A plain callable is handed the first batch with the second, in batch
    # 2's turn; that hand-on peaked over, so the 2 policies left run singly.
    assert heights == [2, 3, 1, 1]


def test_a_shrunk_run_states_its_largest_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(tmp_path, _PROJECTION, _book())
    _a_run_cut_in_threes(monkeypatch, [300 * 2**20, 10 * 2**20])

    auto = run_model_in_batches(config, batch_size="auto")

    assert auto.batch_size == 2


@pytest.mark.skipif(
    not Path("/proc/self/clear_refs").exists(), reason="the kernel's peak is Linux's"
)
def test_measuring_a_batch_keeps_the_process_s_peak() -> None:
    # The kernel keeps one record of the process's peak, and getrusage --
    # what /usr/bin/time reports -- reads it. Reset before each batch, it
    # told a tracer only the last batch's peak: 5.7 GB for a run whose
    # batch 20 had peaked at 9.2 GB. A batch's peak is read off the record
    # without resetting it.
    import resource

    from gaspatchio.runner import _the_batch_s_peak

    def holding(megabytes: int) -> Callable[[], int]:
        def work() -> int:
            block = bytearray(megabytes * 2**20)
            for at in range(0, len(block), 4096):
                block[at] = 1
            return len(block)

        return work

    resident = 0
    _, first = _the_batch_s_peak(holding(300), resident)
    _, second = _the_batch_s_peak(holding(20), resident)

    max_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    assert first >= 300 * 2**20
    # Within a page or two: the record is kept in kB, the samples in bytes.
    assert max_rss >= first - 2**20
    assert second <= first
