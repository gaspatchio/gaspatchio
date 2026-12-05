# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Each batch the run hands over is compared to its rows of the table, by id.

The grade runs the model the way ``gspio run -o`` does, in batches sized to
the machine, and never holds the book's results or the whole table: a
``Grading`` delivery takes each batch, matches its rows to the table's by
policy id -- never by position -- and keeps sums. A run that falls back to
one batch starts the sums again.
"""

from __future__ import annotations

from textwrap import dedent
from typing import TYPE_CHECKING

import polars as pl
import pytest

from gaspatchio.grading import read_expected_table, write_expected_table
from gaspatchio.grading._delivery import Grading, OutputRefused
from gaspatchio.runner import ModelRunConfig, run_model, run_model_in_batches

if TYPE_CHECKING:
    from pathlib import Path

    from gaspatchio.grading import ExpectedTable

_MODEL = """
    import datetime


    def main(af):
        af.doubled = af.sum_assured * 2.0
        af = af.projection.set(
            valuation_date=datetime.date(2025, 1, 1),
            until="maximum_age",
            until_value=100,
            issue_age_column="age",
            frequency="annual",
        )
        af.timeline = af.sum_assured * (af.month + 12)
        return af
"""

_SORTED = """
    def main(af):
        af = af.sort("policy_id", descending=True)
        af.doubled = af.sum_assured * 2.0
        return af
"""

_DROPS_THE_ID = """
    def main(af):
        af.doubled = af.sum_assured * 2.0
        return af.select("doubled")
"""

_TWICE = """
    import polars as pl

    TWICE = pl.DataFrame({"policy_id": [1, 2, 2], "extra": [1.0, 2.0, 3.0]})


    def main(af):
        return af.join(TWICE, on="policy_id", how="inner")
"""

_THE_OLDEST_LIFE = """
    def main(af):
        oldest = af.collect()["age"].max()
        af.doubled = af.sum_assured * 2.0 + (1.0 if oldest > 60 else 0.0)
        return af
"""


def _book() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "policy_id": [1, 2, 3, 4, 5, 6, 7],
            "age": [30, 45, 52, 61, 38, 70, 85],
            "sum_assured": [
                1_000.0,
                2_000.0,
                3_000.0,
                4_000.0,
                5_000.0,
                6_000.0,
                7_000.0,
            ],
        }
    )


def _config(
    tmp_path: Path, model: str, book: pl.DataFrame | None = None
) -> ModelRunConfig:
    (tmp_path / "model.py").write_text(dedent(model))
    (book if book is not None else _book()).write_parquet(
        tmp_path / "model-points.parquet"
    )
    return ModelRunConfig(directory=tmp_path, mode="optimize")


def _table_of(
    tmp_path: Path,
    output: pl.DataFrame,
    variables: dict[str, bool],
    *,
    change: tuple[int, str, int | None, float] | None = None,
) -> ExpectedTable:
    """Write the whole-book output as the expected table, one value changed."""
    frames = []
    for variable, single in variables.items():
        column = output[variable]
        lists = (
            column
            if isinstance(column.dtype, pl.List)
            else output.select(pl.concat_list(variable)).to_series()
        )
        frames.append(
            pl.DataFrame(
                {
                    "policy": output["policy_id"],
                    "variable": [variable] * output.height,
                    "value": lists.cast(pl.List(pl.Float64)),
                    "single": [single] * output.height,
                }
            )
        )
    path = write_expected_table(
        frames,
        tmp_path / "expected.parquet",
        id_column="policy_id",
        source_policies=output.height,
        tool="tests",
        tool_version="1",
        source_digest=None,
    )
    if change is not None:
        policy, variable, period, value = change
        rows = pl.read_parquet(path)
        at = (
            (pl.col("policy") == str(policy))
            & (pl.col("variable") == variable)
            & (
                pl.col("period").is_null()
                if period is None
                else pl.col("period") == period
            )
        )
        rows = rows.with_columns(
            pl.when(at).then(value).otherwise(pl.col("value")).alias("value")
        )
        path = tmp_path / "changed.parquet"
        rows.write_parquet(path)
    return read_expected_table(path)


def _whole(tmp_path: Path) -> pl.DataFrame:
    ran = run_model(_config(tmp_path, _MODEL))
    assert ran.result is not None, ran.error_message
    return ran.result


def test_every_value_of_the_book_matches(tmp_path: Path) -> None:
    table = _table_of(tmp_path, _whole(tmp_path), {"doubled": True, "timeline": False})
    grading = Grading(table, "policy_id")

    run_model_in_batches(_config(tmp_path, _MODEL), batch_size=2, deliver=grading)

    totals = grading.result()
    values = 7 + int(_whole(tmp_path)["timeline"].list.len().sum())
    assert (totals.match, totals.within, totals.over) == (values, 0, 0)
    assert totals.compared_ids == frozenset(str(i) for i in range(1, 8))
    assert totals.variables == frozenset({"doubled", "timeline"})


def test_one_wrong_value_is_one_over_row_by_name(tmp_path: Path) -> None:
    table = _table_of(
        tmp_path,
        _whole(tmp_path),
        {"doubled": True, "timeline": False},
        change=(5, "timeline", 2, 9_999.0),
    )
    grading = Grading(table, "policy_id")

    run_model_in_batches(_config(tmp_path, _MODEL), batch_size=2, deliver=grading)

    totals = grading.result()
    assert totals.over == 1
    row = totals.non_matches.row(0, named=True)
    assert (row["policy"], row["variable"], row["period"]) == ("5", "timeline", 2)


def test_the_sums_are_the_same_at_any_batch_size(tmp_path: Path) -> None:
    table = _table_of(
        tmp_path,
        _whole(tmp_path),
        {"doubled": True, "timeline": False},
        change=(3, "doubled", None, 6_030.0),
    )
    small, large = Grading(table, "policy_id"), Grading(table, "policy_id")

    run_model_in_batches(_config(tmp_path, _MODEL), batch_size=2, deliver=small)
    run_model_in_batches(_config(tmp_path, _MODEL), batch_size=100, deliver=large)

    a, b = small.result(), large.result()
    assert (a.match, a.within, a.over) == (b.match, b.within, b.over)
    assert a.non_matches.equals(b.non_matches)


def test_rows_are_matched_by_id_not_by_position(tmp_path: Path) -> None:
    ran = run_model(_config(tmp_path, _SORTED))
    assert ran.result is not None
    table = _table_of(tmp_path, ran.result, {"doubled": True})
    grading = Grading(table, "policy_id")

    run_model_in_batches(_config(tmp_path, _SORTED), batch_size=3, deliver=grading)

    assert grading.result().over == 0


def test_a_policy_with_no_expected_rows_is_run_and_not_compared(tmp_path: Path) -> None:
    whole = _whole(tmp_path)
    table = _table_of(
        tmp_path, whole.filter(pl.col("policy_id") <= 3), {"doubled": True}
    )
    grading = Grading(table, "policy_id")

    run_model_in_batches(_config(tmp_path, _MODEL), batch_size=2, deliver=grading)

    assert grading.result().compared_ids == frozenset({"1", "2", "3"})


def test_an_output_without_the_id_column_is_refused(tmp_path: Path) -> None:
    table = _table_of(tmp_path, _whole(tmp_path), {"doubled": True})

    with pytest.raises(OutputRefused, match="policy_id"):
        run_model_in_batches(
            _config(tmp_path, _DROPS_THE_ID),
            batch_size=2,
            deliver=Grading(table, "policy_id"),
        )


def test_an_output_holding_a_policy_twice_is_refused(tmp_path: Path) -> None:
    table = _table_of(tmp_path, _whole(tmp_path), {"sum_assured": True})

    with pytest.raises(OutputRefused, match="more than once"):
        run_model_in_batches(
            _config(tmp_path, _TWICE),
            batch_size=100,
            deliver=Grading(table, "policy_id"),
        )


def test_a_variable_the_output_lacks_is_refused(tmp_path: Path) -> None:
    output = _whole(tmp_path).with_columns(pl.col("doubled").alias("tripled"))
    table = _table_of(tmp_path, output, {"tripled": True})

    with pytest.raises(OutputRefused, match="tripled"):
        run_model_in_batches(
            _config(tmp_path, _MODEL), batch_size=2, deliver=Grading(table, "policy_id")
        )


@pytest.mark.parametrize(
    ("variable", "single"), [("doubled", False), ("timeline", True)]
)
def test_a_period_that_does_not_fit_the_column_s_shape_is_refused(
    tmp_path: Path,
    variable: str,
    single: bool,  # noqa: FBT001 -- a parameter of the case
) -> None:
    whole = _whole(tmp_path)
    if variable == "doubled":
        whole = whole.with_columns(
            pl.concat_list("doubled", "doubled").alias("doubled")
        )
    else:
        whole = whole.with_columns(pl.col("timeline").list.first().alias("timeline"))
    table = _table_of(tmp_path, whole, {variable: single})

    with pytest.raises(OutputRefused, match=variable):
        run_model_in_batches(
            _config(tmp_path, _MODEL), batch_size=2, deliver=Grading(table, "policy_id")
        )


def test_a_late_fall_back_to_one_batch_counts_the_book_once(tmp_path: Path) -> None:
    ran = run_model(_config(tmp_path, _THE_OLDEST_LIFE))
    assert ran.result is not None
    table = _table_of(tmp_path, ran.result, {"doubled": True})
    grading = Grading(table, "policy_id")

    run_model_in_batches(
        _config(tmp_path, _THE_OLDEST_LIFE), batch_size=2, deliver=grading
    )

    totals = grading.result()
    assert (totals.match, totals.over) == (7, 0)


def test_a_rehearsal_changes_no_total(tmp_path: Path) -> None:
    whole = _whole(tmp_path)
    table = _table_of(tmp_path, whole, {"doubled": True})
    grading = Grading(table, "policy_id")

    grading.rehearse(whole.head(3))

    totals = grading.result()
    assert (totals.match, totals.within, totals.over) == (0, 0, 0)
    assert totals.compared_ids == frozenset()


def test_a_rehearsal_writes_the_rows_as_run_o_would_and_leaves_no_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Ruled 2026-11-22: the projected time is gspio run -o's, whose trial batches write
    # their rows through the results file's own writer; the grade's do the
    # same, to a scratch file it removes.
    from gaspatchio import _results_file

    whole = _whole(tmp_path)
    table = _table_of(tmp_path, whole, {"doubled": True})
    written: list[tuple[Path, int]] = []

    class Recording(_results_file.ResultsFile):
        def write(self, frame: pl.DataFrame) -> None:
            written.append((self._path, frame.height))
            super().write(frame)

    monkeypatch.setattr(_results_file, "ResultsFile", Recording)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    grading = Grading(table, "policy_id", rehearse_beside=scratch / "results.parquet")

    grading.rehearse(whole.head(3))

    assert [(path.parent, rows) for path, rows in written] == [(scratch, 3)]
    assert list(scratch.iterdir()) == []


_DROPS_POLICY_TWO = """
    def main(af):
        af = af.filter(af.policy_id != 2)
        af.doubled = af.sum_assured * 2.0
        return af
"""


def test_a_policy_the_model_drops_is_missing_not_skipped(tmp_path: Path) -> None:
    # The table's rows are read for the policies a batch's output holds, so
    # a policy the model filtered out was never read, and never counted.
    table = _table_of(tmp_path, _whole(tmp_path), {"doubled": True})
    grading = Grading(table, "policy_id")

    run_model_in_batches(
        _config(tmp_path, _DROPS_POLICY_TWO), batch_size=3, deliver=grading
    )

    totals = grading.result()
    assert (totals.match, totals.missing, totals.over) == (6, 1, 1)
    assert "2" in totals.compared_ids


def test_the_table_is_read_a_batch_s_policies_at_a_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A table of every value of a large book runs to billions of rows, so
    # the grade reads only the rows of the batch in hand.
    from gaspatchio.grading import _expected

    book = pl.DataFrame(
        {
            "policy_id": list(range(1, 20_001)),
            "age": [40] * 20_000,
            "sum_assured": [float(i) for i in range(1, 20_001)],
        }
    )
    config = _config(tmp_path, _SORTED, book)
    ran = run_model(config)
    assert ran.result is not None
    table = _table_of(tmp_path, ran.result, {"doubled": True})
    read: list[int] = []
    reading = _expected.ExpectedTable.rows_for

    def counted(self: _expected.ExpectedTable, policies: object) -> pl.DataFrame:
        rows = reading(self, policies)  # type: ignore[arg-type]
        read.append(rows.height)
        return rows

    monkeypatch.setattr(_expected.ExpectedTable, "rows_for", counted)
    grading = Grading(table, "policy_id")

    run_model_in_batches(config, batch_size=2_000, deliver=grading)

    assert len(read) >= 10  # one read a batch
    assert max(read) <= 2_001  # never more than a batch's rows
    assert grading.result().match == 20_000


# --- book totals: every policy of the run, summed -----------------------------


def _totals_table(
    tmp_path: Path,
    output: pl.DataFrame,
    variables: dict[str, bool],
    *,
    own: bool = False,
    change: tuple[str, int | None, float] | None = None,
) -> ExpectedTable:
    """Write the book's totals of ``output`` (and, with ``own``, its own rows)."""
    frames = []
    for variable, single in variables.items():
        column = output.select(
            pl.col(variable)
            if isinstance(output.schema[variable], pl.List)
            else pl.concat_list(variable),
        ).to_series()
        long = (
            pl.DataFrame({"v": column.cast(pl.List(pl.Float64))})
            .with_columns(pl.int_ranges(pl.col("v").list.len()).alias("t"))
            .explode("v", "t", empty_as_null=False)
            .group_by("t")
            .agg(pl.col("v").sum())
            .sort("t")
        )
        sums = long["v"].to_list()
        if change is not None and change[0] == variable:
            sums[change[1] or 0] = change[2]
        frames.append(
            pl.DataFrame(
                {
                    "policy": [None],
                    "variable": [variable],
                    "value": [sums],
                    "single": [single],
                },
                schema={
                    "policy": pl.String,
                    "variable": pl.String,
                    "value": pl.List(pl.Float64),
                    "single": pl.Boolean,
                },
            )
        )
        if own:
            frames.append(
                pl.DataFrame(
                    {
                        "policy": output["policy_id"].cast(pl.String),
                        "variable": [variable] * output.height,
                        "value": column.cast(pl.List(pl.Float64)),
                        "single": [single] * output.height,
                    }
                )
            )
    path = write_expected_table(
        frames,
        tmp_path / "totals.parquet",
        id_column="policy_id",
        source_policies=output.height,
        tool="tests",
        tool_version="1",
        source_digest=None,
        totals_policies=output.height,
    )
    return read_expected_table(path)


_IDS = frozenset(str(i) for i in range(1, 8))


def test_totals_that_match_are_every_total_matched(tmp_path: Path) -> None:
    whole = _whole(tmp_path)
    table = _totals_table(tmp_path, whole, {"doubled": True, "timeline": False})
    grading = Grading(table, "policy_id", book_ids=_IDS)

    run_model_in_batches(_config(tmp_path, _MODEL), batch_size=2, deliver=grading)

    totals = grading.result()
    assert totals.has_book_totals
    assert (totals.book_totals.match, totals.book_totals.over) == (
        table.totals.height,
        0,
    )
    assert totals.compared == 0
    assert totals.compared_ids == frozenset()


def test_the_totals_are_the_same_at_any_batch_size(tmp_path: Path) -> None:
    table = _totals_table(
        tmp_path,
        _whole(tmp_path),
        {"timeline": False},
        own=True,
        change=("timeline", 3, 1.0),
    )
    small = Grading(table, "policy_id", book_ids=_IDS)
    large = Grading(table, "policy_id", book_ids=_IDS)

    run_model_in_batches(_config(tmp_path, _MODEL), batch_size=2, deliver=small)
    run_model_in_batches(_config(tmp_path, _MODEL), batch_size=100, deliver=large)

    a, b = small.result().book_totals, large.result().book_totals
    assert (a.match, a.over) == (b.match, b.over)
    assert a.over == 1
    assert a.non_matches.equals(b.non_matches)


def test_a_model_that_drops_a_policy_makes_every_total_missing(
    tmp_path: Path,
) -> None:
    table = _totals_table(tmp_path, _whole(tmp_path), {"doubled": True})
    grading = Grading(table, "policy_id", book_ids=_IDS)

    run_model_in_batches(
        _config(tmp_path, _DROPS_POLICY_TWO), batch_size=3, deliver=grading
    )

    book = grading.result().book_totals
    assert (book.missing, book.over, book.match) == (1, 1, 0)


def test_a_late_fall_back_counts_the_totals_once(tmp_path: Path) -> None:
    ran = run_model(_config(tmp_path, _THE_OLDEST_LIFE))
    assert ran.result is not None
    table = _totals_table(tmp_path, ran.result, {"doubled": True})
    grading = Grading(table, "policy_id", book_ids=_IDS)

    run_model_in_batches(
        _config(tmp_path, _THE_OLDEST_LIFE), batch_size=2, deliver=grading
    )

    book = grading.result().book_totals
    assert (book.match, book.over) == (1, 0)


def test_a_rehearsal_changes_no_book_total(tmp_path: Path) -> None:
    whole = _whole(tmp_path)
    table = _totals_table(tmp_path, whole, {"doubled": True})
    grading = Grading(table, "policy_id", book_ids=_IDS)

    grading.rehearse(whole.head(3))

    book = grading.result().book_totals
    assert (book.match, book.within, book.over) == (0, 0, 0)


def test_a_total_for_a_variable_the_output_lacks_is_refused(tmp_path: Path) -> None:
    output = _whole(tmp_path).with_columns(pl.col("doubled").alias("lapses"))
    table = _totals_table(tmp_path, output, {"lapses": True})

    with pytest.raises(OutputRefused, match="lapses"):
        run_model_in_batches(
            _config(tmp_path, _MODEL),
            batch_size=2,
            deliver=Grading(table, "policy_id", book_ids=_IDS),
        )


def test_a_total_whose_period_does_not_fit_the_column_is_refused(
    tmp_path: Path,
) -> None:
    whole = _whole(tmp_path).with_columns(
        pl.col("timeline").list.first().alias("timeline")
    )
    table = _totals_table(tmp_path, whole, {"timeline": True})

    with pytest.raises(OutputRefused, match="timeline"):
        run_model_in_batches(
            _config(tmp_path, _MODEL),
            batch_size=2,
            deliver=Grading(table, "policy_id", book_ids=_IDS),
        )


def test_a_table_without_totals_has_none(tmp_path: Path) -> None:
    table = _table_of(tmp_path, _whole(tmp_path), {"doubled": True})
    grading = Grading(table, "policy_id")

    run_model_in_batches(_config(tmp_path, _MODEL), batch_size=2, deliver=grading)

    totals = grading.result()
    assert not totals.has_book_totals
    assert totals.book_totals.match == totals.book_totals.over == 0


# --- the final review's findings ----------------------------------------------

_NO_TIMELINE_FOR_THREE = """
    import polars as pl

    CLAIMS = pl.DataFrame(
        {
            "policy_id": [1, 2, 3, 4, 5, 6, 7],
            "claims": [[1.0, 2.0], [1.0, 2.0], None, [1.0, 2.0], [1.0, 2.0],
                       [1.0, 2.0], [1.0, 2.0]],
        },
        schema={"policy_id": pl.Int64, "claims": pl.List(pl.Float64)},
    )


    def main(af):
        return af.join(CLAIMS, on="policy_id", how="left")
"""


def _claims_totals(tmp_path: Path, sums: list[float]) -> ExpectedTable:
    path = write_expected_table(
        pl.DataFrame(
            {"policy": [None], "variable": ["claims"], "value": [sums]},
            schema={
                "policy": pl.String,
                "variable": pl.String,
                "value": pl.List(pl.Float64),
            },
        ),
        tmp_path / "claims.parquet",
        id_column="policy_id",
        source_policies=7,
        tool="tests",
        tool_version="1",
        source_digest=None,
        totals_policies=7,
    )
    return read_expected_table(path)


def test_a_policy_with_no_timeline_makes_that_variable_s_totals_missing(
    tmp_path: Path,
) -> None:
    # Six policies give [1, 2]; policy 3 gives no timeline at all. The sums
    # the six give equal the table's, but they are not the book's.
    table = _claims_totals(tmp_path, [6.0, 12.0])
    grading = Grading(table, "policy_id", book_ids=_IDS)

    run_model_in_batches(
        _config(tmp_path, _NO_TIMELINE_FOR_THREE), batch_size=3, deliver=grading
    )

    book = grading.result().book_totals
    assert (book.missing, book.match) == (2, 0)


def test_totalled_timelines_are_summed_in_groups_bounded_by_their_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # One variable at a time cost a grade 16.8 times its run at 3,641
    # variables; all at once held every one's values together. Groups of a
    # bounded number of values take both.
    from gaspatchio.grading import _delivery

    output = pl.DataFrame({name: [[1.0] * 5, [2.0] * 5] for name in ("a", "b", "c")})
    monkeypatch.setattr(_delivery, "_VALUES_A_GROUP", 25)

    assert _delivery._groups(output, ["a", "b", "c"]) == [["a", "b"], ["c"]]  # noqa: SLF001


def test_the_policies_the_output_lacks_are_named(tmp_path: Path) -> None:
    table = _totals_table(tmp_path, _whole(tmp_path), {"doubled": True})
    grading = Grading(table, "policy_id", book_ids=_IDS)

    run_model_in_batches(
        _config(tmp_path, _DROPS_POLICY_TWO), batch_size=3, deliver=grading
    )

    totals = grading.result()
    assert totals.not_given == ("2",)
    assert totals.not_given_count == 1


def test_the_result_is_the_same_asked_twice(tmp_path: Path) -> None:
    table = _totals_table(tmp_path, _whole(tmp_path), {"doubled": True}, own=True)
    grading = Grading(table, "policy_id", book_ids=_IDS)
    run_model_in_batches(
        _config(tmp_path, _DROPS_POLICY_TWO), batch_size=3, deliver=grading
    )

    first, second = grading.result(), grading.result()

    assert (first.missing, first.book_totals.missing) == (1, 1)
    assert (second.missing, second.book_totals.missing) == (1, 1)


_TIMELINES_OF_TWO_LENGTHS = """
    import polars as pl

    FLOWS = pl.DataFrame(
        {
            "policy_id": [1, 2, 3, 4, 5, 6, 7],
            "claims": [[1.0, 2.0, 3.0]] * 7,
            "lapses": [[0.5]] * 3 + [[0.5, float("nan")]] + [[0.5, 0.25]] * 3,
        },
        schema={
            "policy_id": pl.Int64,
            "claims": pl.List(pl.Float64),
            "lapses": pl.List(pl.Float64),
        },
    )


    def main(af):
        return af.join(FLOWS, on="policy_id", how="left")
"""


def test_totals_of_timelines_of_different_lengths_sum_as_each_alone(
    tmp_path: Path,
) -> None:
    # Summed together where a policy's timelines share a length, alone where
    # they do not: the totals are the same either way, a NaN still a gap.
    whole = run_model(_config(tmp_path, _TIMELINES_OF_TWO_LENGTHS))
    assert whole.result is not None
    # The source's totals are of clean values; the model's NaN is its own.
    source = whole.result.with_columns(
        pl.col("lapses").list.eval(pl.element().fill_nan(0.0))
    )
    table = _totals_table(tmp_path, source, {"claims": False, "lapses": False})
    grading = Grading(table, "policy_id", book_ids=_IDS)

    run_model_in_batches(
        _config(tmp_path, _TIMELINES_OF_TWO_LENGTHS), batch_size=3, deliver=grading
    )

    book = grading.result().book_totals
    # claims: 3 totals, all matching; lapses: period 0 matches, period 1
    # holds policy 4's NaN, so it is missing.
    assert (book.match, book.missing) == (4, 1)
