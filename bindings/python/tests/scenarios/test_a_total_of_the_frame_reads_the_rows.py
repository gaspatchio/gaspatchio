# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A frame's own total is refused inside a model whose rows are not the whole book.

``af.max()`` answers at once, from the rows in the frame, and the number leaves
the frame's record. A model that sized its projection from it returned one
total at ``batch_size=2`` and another at ``batch_size=1``, with no message.
Where the frame is the book the total stands, and so does one taken of a
finished run.
"""

from __future__ import annotations

import datetime
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Literal

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, run_aggregated, run_to_parquet
from gaspatchio.runner import ModelRunConfig, run_single_policy
from gaspatchio.scenarios import (
    ScenarioRun,
    Sum,
    for_each_scenario,
    with_scenarios,
)
from gaspatchio.scenarios.shocks import AdditiveShock

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from gaspatchio.scenarios._result import ScenarioResult

BOOK = pl.DataFrame({"policy_id": ["A", "B"], "term_y": [5, 10], "sa": [100.0, 300.0]})
TOTALS: list[tuple[str, Callable[[ActuarialFrame], object]]] = [
    ("max", lambda af: af.max()),
    ("min", lambda af: af.min()),
    ("mean", lambda af: af.mean()),
    ("std", lambda af: af.std()),
    ("var", lambda af: af.var()),
    ("median", lambda af: af.median()),
    ("sum", lambda af: af.sum()),
    ("count", lambda af: af.count()),
    ("product", lambda af: af.product()),
    ("quantile", lambda af: af.quantile(0.5)),
]


def sized_from_the_longest_term(af: ActuarialFrame) -> ActuarialFrame:
    """Pay 1 a year over a grid as long as the longest term in the frame."""
    years = int(af.max()["term_y"])
    af = af.projection.set(
        valuation_date=datetime.date(2025, 1, 1),
        until="term_years",
        until_value=years,
        frequency="annual",
    )
    af.paid = af.sa * (af.month >= 0)
    af.total = af.paid.list.sum()
    return af


@pytest.mark.parametrize(("verb", "total"), TOTALS, ids=[verb for verb, _ in TOTALS])
def test_every_total_is_refused_where_the_book_is_cut(
    verb: str, total: Callable[[ActuarialFrame], object]
) -> None:
    """Each of the ten names itself in the refusal."""

    def model(af: ActuarialFrame) -> ActuarialFrame:
        total(af)
        af.out = af.sa * 1.0
        return af

    with pytest.raises(ValueError, match=rf"af\.{verb}\(\) reads every row"):
        run_aggregated(model, BOOK, aggregations=(Sum("out").alias("t"),), batch_size=1)


def test_a_projection_sized_from_a_total_is_refused_in_batches() -> None:
    """The refusal names the ways to write the figure; one batch gives the book's."""
    whole = run_aggregated(
        sized_from_the_longest_term,
        BOOK,
        aggregations=(Sum("total").alias("t"),),
        batch_size=2,
    )
    assert float(whole.t) == pytest.approx(400.0 * 11)
    with pytest.raises(ValueError, match="Take the figure over the book before"):
        run_aggregated(
            sized_from_the_longest_term,
            BOOK,
            aggregations=(Sum("total").alias("t"),),
            batch_size=1,
        )


def test_the_parquet_runner_refuses_it_too(tmp_path: Path) -> None:
    """The second batch runner cuts the book the same way."""
    with pytest.raises(ValueError, match=r"af\.max\(\) reads every row"):
        run_to_parquet(
            sized_from_the_longest_term, BOOK, tmp_path / "out", batch_size=1
        )


def _two_scenarios() -> ScenarioRun:
    return ScenarioRun(
        shocks={"base": [], "again": []},
        aggregations=(Sum("total").alias("t").over("scenario_id"),),
    )


def test_scenarios_sharing_a_batch_refuse_it() -> None:
    """The rows are every scenario's copy of the book, and the way out is named."""
    with pytest.raises(ValueError, match="every scenario's copy of every policy") as no:
        _two_scenarios().run(
            ActuarialFrame(BOOK), sized_from_the_longest_term, batch_size=2
        )
    assert "run one scenario per batch, batch_size=1" in str(no.value)


def test_one_scenario_per_batch_answers_from_its_whole_book() -> None:
    """Each scenario totals what the book totals on its own."""
    alone = sized_from_the_longest_term(ActuarialFrame(BOOK)).collect()["total"].sum()
    result = _two_scenarios().run(
        ActuarialFrame(BOOK), sized_from_the_longest_term, batch_size=1
    )
    assert result.aggregations["t"]["t"].to_list() == pytest.approx([alone, alone])


READ_ON = [
    pytest.param(lambda af: af, id="handed"),
    pytest.param(lambda af: ActuarialFrame(af.collect()), id="rebuilt"),
]


def _longest_term_of(
    read_on: Callable[[ActuarialFrame], ActuarialFrame],
) -> Callable[..., ActuarialFrame]:
    def model(af: ActuarialFrame, **_: object) -> ActuarialFrame:
        af.out = af.sa * 0.0 + float(read_on(af).max()["term_y"])
        return af

    return model


@pytest.mark.parametrize("batch_size", [1, 2])
@pytest.mark.parametrize("read_on", READ_ON)
def test_a_book_already_crossed_is_refused_at_any_batch_size(
    read_on: Callable[[ActuarialFrame], ActuarialFrame], batch_size: int
) -> None:
    """Every batch holds both of the book's own scenarios, so 1 is no way out."""
    crossed = with_scenarios(ActuarialFrame(BOOK), ["x", "y"], scenario_column="outer")
    with pytest.raises(ValueError, match=r"af\.max\(\) reads every row") as refused:
        for_each_scenario(
            crossed,
            ["p", "q"],
            _longest_term_of(read_on),
            aggregations=(Sum("out").alias("t"),),
            batch_size=batch_size,
        )
    assert "batch_size=1" not in str(refused.value)


@pytest.mark.parametrize("read_on", READ_ON)
def test_a_plan_inside_a_batch_answers_only_from_the_whole_book(
    read_on: Callable[[ActuarialFrame], ActuarialFrame],
) -> None:
    """One scenario of a batch is not one scenario of the book."""

    def outer(af: ActuarialFrame) -> ActuarialFrame:
        inner = for_each_scenario(
            af,
            ["base"],
            _longest_term_of(read_on),
            aggregations=(Sum("out").alias("t"),),
            batch_size=1,
        )
        af.out = af.sa * 0.0 + float(inner.aggregations["t"])
        return af

    folds = (Sum("out").alias("t"),)
    with pytest.raises(ValueError, match=r"af\.max\(\) reads every row") as refused:
        run_aggregated(outer, BOOK, aggregations=folds, batch_size=1)
    assert "batch_size=1" not in str(refused.value)
    assert "at least the number of policies" in str(refused.value)
    whole = run_aggregated(outer, BOOK, aggregations=folds, batch_size=2)
    assert float(whole.aggregations["t"]) == pytest.approx(2 * 2 * 10.0)


def _longest_term_in_polars(af: ActuarialFrame, **_: object) -> ActuarialFrame:
    values = af.collect().with_columns(pl.col("term_y").max().alias("longest"))
    af = ActuarialFrame(values)
    af.out = af.sa * 0.0 + af.longest
    return af


def test_a_column_made_in_polars_inside_a_nested_plan_needs_the_whole_book() -> None:
    """The rebuild is judged at one scenario per batch, as it is with no plan."""

    def outer(af: ActuarialFrame) -> ActuarialFrame:
        inner = for_each_scenario(
            af,
            ["base"],
            _longest_term_in_polars,
            aggregations=(Sum("out").alias("t"),),
            batch_size=1,
        )
        af.out = af.sa * 0.0 + float(inner.aggregations["t"])
        return af

    folds = (Sum("out").alias("t"),)
    with pytest.raises(ValueError, match="values the batch did not hold") as refused:
        run_aggregated(outer, BOOK, aggregations=folds, batch_size=1)
    assert "batch_size=1" not in str(refused.value)
    assert "at least the number of policies" in str(refused.value)
    whole = run_aggregated(outer, BOOK, aggregations=folds, batch_size=2)
    assert float(whole.aggregations["t"]) == pytest.approx(2 * 2 * 10.0)


@pytest.mark.parametrize("batch_size", [1, 2])
def test_a_column_made_in_polars_on_a_crossed_book_is_refused(batch_size: int) -> None:
    """The rows hold both of the book's own scenarios at any batch size."""
    crossed = with_scenarios(ActuarialFrame(BOOK), ["x", "y"], scenario_column="outer")
    with pytest.raises(ValueError, match="values the batch did not hold") as refused:
        for_each_scenario(
            crossed,
            ["p", "q"],
            _longest_term_in_polars,
            aggregations=(Sum("out").alias("t"),),
            batch_size=batch_size,
        )
    assert "batch_size=1" not in str(refused.value)


@pytest.mark.parametrize("batch_size", [1, 2])
def test_a_side_table_crossed_before_the_run_stands(batch_size: int) -> None:
    """It was built before the run, whatever it was crossed with."""
    side = with_scenarios(ActuarialFrame({"rate": [7.0, 9.0]}), ["base", "again"])

    def model(af: ActuarialFrame) -> ActuarialFrame:
        af.total = af.sa * 0.0 + float(side.max()["rate"])
        return af

    result = _two_scenarios().run(ActuarialFrame(BOOK), model, batch_size=batch_size)
    assert result.aggregations["t"]["t"].to_list() == pytest.approx(
        [9.0 * BOOK.height] * 2
    )


@pytest.mark.parametrize("batch_size", [1, 2])
@pytest.mark.parametrize("runner", ["plan", "each"])
def test_a_shocked_term_cannot_lengthen_another_scenario(
    runner: str, batch_size: int
) -> None:
    """Base showed 4,400 alone and 6,400 beside a scenario with longer terms."""

    def model(af: ActuarialFrame) -> ActuarialFrame:
        af = sized_from_the_longest_term(af)
        af.total = af.total * (af.term_y > 0)
        return af

    shocks = {"base": [], "longer": [AdditiveShock(delta=5, column="term_y")]}
    folds = (Sum("total").alias("t").over("scenario_id"),)
    book = ActuarialFrame(BOOK)

    def run() -> ScenarioResult:
        if runner == "plan":
            plan = ScenarioRun(shocks=shocks, aggregations=folds)
            return plan.run(book, model, batch_size=batch_size)
        return for_each_scenario(
            book, shocks, model, aggregations=folds, batch_size=batch_size
        )

    if batch_size == 1:
        by_scenario = dict(run().aggregations["t"].iter_rows())
        assert by_scenario["base"] == pytest.approx(4_400.0)
        alone = ActuarialFrame(BOOK.with_columns(pl.col("term_y") + 5))
        longer = model(alone).collect()["total"].sum()
        assert by_scenario["longer"] == pytest.approx(longer)
        return
    with pytest.raises(ValueError, match=r"af\.max\(\) reads every row of the frame"):
        run()


@pytest.mark.parametrize(
    "rebuilt",
    [
        pytest.param(lambda af: ActuarialFrame(af.collect()), id="whole"),
        pytest.param(
            lambda af: ActuarialFrame(af.collect().select("term_y")), id="one-column"
        ),
        pytest.param(
            lambda af: ActuarialFrame(af.collect()).filter(pl.col("term_y") > 0),
            id="then-filtered",
        ),
    ],
)
def test_a_frame_rebuilt_from_the_crossed_values_is_refused(
    rebuilt: Callable[[ActuarialFrame], ActuarialFrame],
) -> None:
    """The rebuilt frame has no record of the axis; its rows are crossed still."""

    def model(af: ActuarialFrame) -> ActuarialFrame:
        af.out = af.term_y * 0.0 + float(rebuilt(af).max()["term_y"])
        return af

    with pytest.raises(ValueError, match=r"af\.max\(\) reads every row of the frame"):
        for_each_scenario(
            ActuarialFrame(BOOK),
            {"base": [], "longer": [AdditiveShock(delta=5, column="term_y")]},
            model,
            aggregations=(Sum("out").alias("t").over("scenario_id"),),
            batch_size=2,
        )


def test_a_side_table_s_total_stands_in_a_scenario_plan() -> None:
    """A table built before the run holds no scenario's copy of anything."""
    side = ActuarialFrame(pl.DataFrame({"k": [1, 2], "loading": [3.0, 7.0]}))

    def model(af: ActuarialFrame) -> ActuarialFrame:
        kept = side.filter(pl.col("k") > 0)
        af.out = af.sa * 0.0 + float(kept.max()["loading"])
        return af

    plan = ScenarioRun(
        shocks={"base": [], "again": []},
        aggregations=(Sum("out").alias("t"),),
    )
    result = plan.run(ActuarialFrame(BOOK), model, batch_size=2)
    assert float(result.aggregations["t"]) == pytest.approx(28.0)


@pytest.mark.parametrize("batch_size", [1, 2, "auto"])
def test_a_side_table_s_total_stands_in_batches(
    batch_size: int | Literal["auto"],
) -> None:
    """The same table answers 7 in every batch, however the book is cut."""
    side = ActuarialFrame(pl.DataFrame({"k": [1, 2], "loading": [3.0, 7.0]}))

    def model(af: ActuarialFrame) -> ActuarialFrame:
        kept = side.filter(pl.col("k") > 0)
        af.out = af.sa * float(side.max()["loading"]) + float(kept.sum()["loading"])
        return af

    result = run_aggregated(
        model, BOOK, aggregations=(Sum("out").alias("t"),), batch_size=batch_size
    )
    assert float(result.aggregations["t"]) == pytest.approx(400.0 * 7 + 2 * 10)


@pytest.mark.parametrize(
    "over_the_batch",
    [
        pytest.param(lambda af, _: ActuarialFrame(af.collect()), id="rebuilt"),
        pytest.param(
            lambda af, _: ActuarialFrame(af.collect()).filter(pl.col("sa") > 0),
            id="then-filtered",
        ),
        pytest.param(
            lambda af, side: ActuarialFrame(af.collect(), continue_from=side),
            id="continued-from-the-table",
        ),
    ],
)
def test_a_frame_over_the_batch_s_values_is_refused(
    over_the_batch: Callable[[ActuarialFrame, ActuarialFrame], ActuarialFrame],
) -> None:
    """A frame the model builds inside the run is the run's, whatever it follows."""
    side = ActuarialFrame(
        pl.DataFrame({"policy_id": ["A", "B"], "loading": [3.0, 7.0]})
    )
    side.collect()

    def model(af: ActuarialFrame) -> ActuarialFrame:
        af.out = af.sa * 0.0 + float(over_the_batch(af, side).count()["policy_id"])
        return af

    with pytest.raises(ValueError, match=r"af\.count\(\) reads every row"):
        run_aggregated(model, BOOK, aggregations=(Sum("out").alias("t"),), batch_size=1)


def test_a_frame_built_in_one_batch_is_refused_in_the_next() -> None:
    """Kept outside the model, it still holds the first batch's rows."""
    kept: list[ActuarialFrame] = []

    def model(af: ActuarialFrame) -> ActuarialFrame:
        if kept:
            kept[0].count()
        kept.append(ActuarialFrame(af.collect()))
        af.out = af.sa * 1.0
        return af

    with pytest.raises(ValueError, match=r"af\.count\(\) reads every row"):
        run_aggregated(model, BOOK, aggregations=(Sum("out").alias("t"),), batch_size=1)
    assert len(kept) == 1


@pytest.mark.parametrize("how", ["left", "inner", "semi", "anti", "cross"])
@pytest.mark.parametrize("runner", ["aggregated", "parquet", "scenarios"])
def test_a_side_table_joined_to_another_stands(
    how: Literal["left", "inner", "semi", "anti", "cross"],
    runner: str,
    tmp_path: Path,
) -> None:
    """Neither table holds the run's rows, in this run or in a later one."""
    other = pl.DataFrame({"k": [1, 2], "extra": [1.0, 2.0]})
    if how == "anti":
        other = other.with_columns(k=pl.col("k") + 5)
    if how == "cross":
        other = other.select("extra")
    on = None if how == "cross" else "k"
    side = ActuarialFrame(pl.DataFrame({"k": [1, 2], "loading": [3.0, 7.0]}))

    def joins(af: ActuarialFrame) -> ActuarialFrame:
        af.out = af.sa * 0.0 + float(side.join(other, on=on, how=how).max()["loading"])
        return af

    def reads(af: ActuarialFrame) -> ActuarialFrame:
        af.out = af.sa * 0.0 + float(side.max()["loading"])
        return af

    def run(model: Callable[[ActuarialFrame], ActuarialFrame], name: str) -> float:
        total = (Sum("out").alias("t"),)
        if runner == "aggregated":
            result = run_aggregated(model, BOOK, aggregations=total, batch_size=1)
            return float(result.aggregations["t"])
        if runner == "parquet":
            run_to_parquet(model, BOOK, tmp_path / name, batch_size=1)
            written = pl.read_parquet(tmp_path / name / "*.parquet")
            return float(written["out"].sum())
        plan = ScenarioRun(shocks={"base": [], "again": []}, aggregations=total)
        both = plan.run(ActuarialFrame(BOOK), model, batch_size=2)
        return float(both.aggregations["t"]) / 2

    assert run(joins, "joins") == pytest.approx(14.0)
    assert run(reads, "reads") == pytest.approx(14.0)


def _built_on_a_thread(af: ActuarialFrame) -> ActuarialFrame:
    """Rebuild the batch where the runner's context does not reach."""
    values = af.collect().with_columns(loading=pl.lit(1.0))
    with ThreadPoolExecutor(1) as pool:
        return pool.submit(ActuarialFrame, values).result()


@pytest.mark.parametrize(
    "taken_from_the_batch",
    [
        pytest.param(
            lambda af, side: side.join(af.collect(), on="policy_id", how="inner"),
            id="joined",
        ),
        pytest.param(
            lambda af, side: side.filter(
                pl.col("policy_id").is_in(af.collect()["policy_id"].to_list())
            ),
            id="filtered",
        ),
        pytest.param(
            lambda af, side: side.join(
                af.profile()[0].select("policy_id"), on="policy_id", how="semi"
            ),
            id="from-a-profile",
        ),
        pytest.param(
            lambda af, _: _built_on_a_thread(af),
            id="built-on-a-thread",
        ),
    ],
)
def test_batch_values_put_into_a_side_table_are_not_seen(
    taken_from_the_batch: Callable[[ActuarialFrame, ActuarialFrame], ActuarialFrame],
) -> None:
    """A stated limit: the total is the batch's one row, and nothing refuses it."""

    def model(af: ActuarialFrame) -> ActuarialFrame:
        side = tables.pop()
        af.out = af.sa * 0.0 + float(taken_from_the_batch(af, side).count()["loading"])
        return af

    table = pl.DataFrame({"policy_id": ["A", "B"], "loading": [3.0, 7.0]})
    tables = [ActuarialFrame(table) for _ in BOOK["policy_id"]]
    result = run_aggregated(
        model, BOOK, aggregations=(Sum("out").alias("t"),), batch_size=1
    )
    assert float(result.aggregations["t"]) == pytest.approx(2.0)


def test_a_batch_figure_assigned_to_a_side_table_is_not_seen() -> None:
    """A stated limit: each batch reads back its own longest term, 5 then 10."""
    side = ActuarialFrame(pl.DataFrame({"k": [1, 2]}))

    def model(af: ActuarialFrame) -> ActuarialFrame:
        side.longest = pl.lit(int(af.collect()["term_y"].max()))
        af.out = af.sa * 0.0 + float(side.max()["longest"])
        return af

    result = run_aggregated(
        model, BOOK, aggregations=(Sum("out").alias("t"),), batch_size=1
    )
    assert float(result.aggregations["t"]) == pytest.approx(5.0 + 10.0)


def test_crossed_values_joined_into_a_side_table_are_not_seen() -> None:
    """A stated limit: the base scenario pays for the longer one's 15 years."""
    side = ActuarialFrame(pl.DataFrame({"policy_id": ["A", "B"]}))

    def model(af: ActuarialFrame) -> ActuarialFrame:
        crossed = af.collect().select("policy_id", "term_y")
        longest = side.join(crossed, on="policy_id", how="inner").max()["term_y"]
        af.out = af.term_y * 0.0 + float(longest)
        return af

    plan = ScenarioRun(
        shocks={"base": [], "longer": [AdditiveShock(delta=5, column="term_y")]},
        aggregations=(Sum("out").alias("t"),),
    )
    result = plan.run(ActuarialFrame(BOOK), model, batch_size=2)
    assert float(result.aggregations["t"]) == pytest.approx(4 * 15.0)


def test_a_scenario_plan_leads_with_each_policy_s_own_horizon() -> None:
    """The book's unshocked longest term is the wrong length for a shocked one."""
    plan = ScenarioRun(
        shocks={"base": [], "longer": [AdditiveShock(delta=5, column="term_y")]},
        aggregations=(Sum("total").alias("t").over("scenario_id"),),
    )
    with pytest.raises(ValueError, match="unless a scenario shocks") as refused:
        plan.run(ActuarialFrame(BOOK), sized_from_the_longest_term, batch_size=2)
    message = str(refused.value)
    assert message.index("own horizon") < message.index("over the book before")


def test_the_parquet_runner_s_default_answers_a_book_that_fits(tmp_path: Path) -> None:
    """The policies it measures first are not written, so they are not judged."""
    run_to_parquet(sized_from_the_longest_term, BOOK, tmp_path / "auto")
    written = pl.read_parquet(tmp_path / "auto" / "*.parquet")
    assert float(written["total"].sum()) == pytest.approx(400.0 * 11)


def test_the_parquet_runner_s_default_refuses_a_book_it_cuts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Measuring first does not let a cut book through, and nothing is written."""
    monkeypatch.setattr(
        "gaspatchio.scenarios._spill.size_to_budget", lambda *_args, **_kwargs: 1
    )
    with pytest.raises(ValueError, match=r"af\.max\(\) reads every row of the frame"):
        run_to_parquet(sized_from_the_longest_term, BOOK, tmp_path / "cut")
    assert list((tmp_path / "cut").glob("*.parquet")) == []


def test_the_aggregating_runner_s_default_refuses_it() -> None:
    """There the policies measured first are folded into the answer."""
    with pytest.raises(ValueError, match=r"batch_size='auto'"):
        run_aggregated(
            sized_from_the_longest_term, BOOK, aggregations=(Sum("total").alias("t"),)
        )


def test_a_total_stands_again_after_a_refused_run() -> None:
    """The refusal ends with the run that was refused."""
    with pytest.raises(ValueError, match=r"af\.max\(\) reads every row"):
        run_aggregated(
            sized_from_the_longest_term,
            BOOK,
            aggregations=(Sum("total").alias("t"),),
            batch_size=1,
        )
    assert ActuarialFrame(BOOK).max()["term_y"] == 10


def test_a_total_outside_a_runner_stands() -> None:
    """The author's report on a frame, crossed with scenarios or not, is unchanged."""
    assert ActuarialFrame(BOOK).max()["term_y"] == 10
    crossed = with_scenarios(ActuarialFrame(BOOK), ["base", "up"])
    assert crossed.sum()["sa"] == 800.0


def test_one_policy_s_run_takes_the_book_s_total(tmp_path: Path) -> None:
    """``gspio run --policies A`` showed 600, a grid sized from A alone."""
    BOOK.write_parquet(tmp_path / "book.parquet")
    (tmp_path / "model.py").write_text(
        "def main(af, params=None):\n"
        "    af.longest = af.sa * 0.0 + int(af.max()['term_y'])\n"
        "    return af\n"
    )
    ran = run_single_policy(
        ModelRunConfig(
            directory=tmp_path,
            model_file="model.py",
            model_points_file="book.parquet",
            id_column_name="policy_id",
        ),
        policy_id="A",
    )
    assert ran.result is not None
    assert ran.result["longest"].to_list() == [10.0]
    assert "af.max()" in str(ran.route)
