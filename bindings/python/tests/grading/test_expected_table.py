# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The expected table: one row a value, written with its source's counts.

The grade compares a model's output to a table of the values its source
gives, one row for each: the policy, the model's column, the position in
that column's timeline, and the value. The writer numbers each timeline
itself, so nobody types a period, and records the source's policy count and
the id column in the file, so the report never invents either.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import polars as pl
import pyarrow.parquet as pq
import pytest

from gaspatchio.grading import (
    ExpectedTableRefused,
    read_expected_table,
    refuse_totals_over_another_book,
    the_id_column,
    write_expected_table,
)

if TYPE_CHECKING:
    from pathlib import Path


def _timelines() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "policy": ["P1", "P1", "P2"],
            "variable": ["reserve", "premium", "reserve"],
            "value": [[10.0, 20.0, 30.0], [5.0], [11.0, 21.0, 31.0]],
        }
    )


def _written(tmp_path: Path, **counts: object) -> Path:
    return write_expected_table(
        _timelines(),
        tmp_path / "expected.parquet",
        id_column=str(counts.get("id_column", "policy_id")),
        source_policies=counts.get("source_policies", 2),  # type: ignore[arg-type]
        tool="the-tests",
        tool_version="1",
        source_digest="sha256:abc",
    )


def _table(tmp_path: Path, rows: dict[str, list[object]], name: str = "t.csv") -> Path:
    path = tmp_path / name
    frame = pl.DataFrame(rows, strict=False)
    if name.endswith(".csv"):
        frame.write_csv(path)
    else:
        frame.write_parquet(path)
    return path


def test_the_writer_numbers_a_timeline_from_0(tmp_path: Path) -> None:
    rows = pl.read_parquet(_written(tmp_path)).sort("policy", "variable", "period")

    reserve = rows.filter(pl.col("policy") == "P1", pl.col("variable") == "reserve")
    assert reserve["period"].to_list() == [0, 1, 2]
    assert reserve["value"].to_list() == [10.0, 20.0, 30.0]
    assert rows.columns == ["policy", "variable", "period", "value"]


def test_a_single_value_has_no_period(tmp_path: Path) -> None:
    timelines = pl.DataFrame(
        {"policy": ["P1"], "variable": ["sum_assured"], "value": [100_000.0]}
    )
    path = write_expected_table(
        timelines,
        tmp_path / "e.parquet",
        id_column="policy_id",
        source_policies=None,
        tool="t",
        tool_version="1",
        source_digest=None,
    )

    rows = pl.read_parquet(path)
    assert rows["period"].to_list() == [None]
    assert rows["value"].to_list() == [100_000.0]


def test_the_counts_ride_in_the_file_s_metadata(tmp_path: Path) -> None:
    path = _written(tmp_path, source_policies=12)

    table = read_expected_table(path)
    metadata = pq.ParquetFile(path).metadata.metadata or {}

    assert table.source_policies == 12
    assert table.id_column == "policy_id"
    assert table.tool == "the-tests 1"
    assert metadata[b"gaspatchio.expected.format"] == b"1"
    assert table.policies == frozenset({"P1", "P2"})
    assert table.variables == frozenset({"reserve", "premium"})
    assert table.scales == {"reserve": 31.0, "premium": 5.0}


def test_a_csv_has_no_count(tmp_path: Path) -> None:
    path = _table(
        tmp_path,
        {"policy": ["P1"], "variable": ["x"], "period": [0], "value": [1.0]},
    )

    table = read_expected_table(path)

    assert table.source_policies is None
    assert table.id_column is None
    assert table.tool is None


@pytest.mark.parametrize(
    ("rows", "said"),
    [
        (
            {"policy": [], "variable": [], "period": [], "value": []},
            "no rows",
        ),
        (
            {
                "policy": ["P1", "P1"],
                "variable": ["x", "x"],
                "period": [0, 0],
                "value": [1.0, 2.0],
            },
            "more than once",
        ),
        (
            {"policy": ["P1"], "variable": ["x"], "period": [0], "value": [None]},
            "no value",
        ),
        (
            {
                "policy": ["P1"],
                "variable": ["x"],
                "period": [0],
                "value": [float("nan")],
            },
            "no value",
        ),
        (
            {"policy": ["P1"], "variable": ["x"], "period": [0], "value": ["high"]},
            "a number",
        ),
        ({"policy": ["P1"], "variable": ["x"], "value": [1.0]}, "'period'"),
    ],
    ids=["empty", "duplicate", "null", "nan", "text", "no-period-column"],
)
def test_a_table_that_cannot_be_compared_is_refused_by_name(
    tmp_path: Path, rows: dict[str, list[object]], said: str
) -> None:
    path = _table(tmp_path, rows, "t.parquet")

    with pytest.raises(ExpectedTableRefused, match=said):
        read_expected_table(path)


def test_a_duplicate_is_named_by_its_row(tmp_path: Path) -> None:
    path = _table(
        tmp_path,
        {
            "policy": ["P1", "P1", "P2"],
            "variable": ["x", "x", "x"],
            "period": [3, 3, 0],
            "value": [1.0, 2.0, 1.0],
        },
        "t.parquet",
    )

    with pytest.raises(ExpectedTableRefused, match=r"P1.*x.*3"):
        read_expected_table(path)


def test_rows_for_reads_only_that_batch_s_policies(tmp_path: Path) -> None:
    table = read_expected_table(_written(tmp_path))

    rows = table.rows_for(["P2"])

    assert set(rows["policy"]) == {"P2"}
    assert rows.height == 3


def test_ids_compare_as_text(tmp_path: Path) -> None:
    path = _table(
        tmp_path,
        {
            "policy": ["7", "007"],
            "variable": ["x", "x"],
            "period": [0, 0],
            "value": [1.0, 2.0],
        },
    )
    table = read_expected_table(path)

    assert table.policies == frozenset({"7", "007"})
    assert table.rows_for(["7"])["value"].to_list() == [1.0]


def _book() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "policy_id": [1, 2],
            "contract": ["P1", "P2"],
            "age": [30, 30],
            "sum_assured": [1.0, 2.0],
        }
    )


def test_the_recorded_id_column_is_used(tmp_path: Path) -> None:
    table = read_expected_table(_written(tmp_path, id_column="contract"))

    assert the_id_column(_book(), table) == "contract"


def test_a_recorded_id_column_the_book_lacks_is_refused(tmp_path: Path) -> None:
    table = read_expected_table(_written(tmp_path, id_column="policy_number"))

    with pytest.raises(ExpectedTableRefused, match="policy_number"):
        the_id_column(_book(), table)


def test_among_several_candidates_the_table_s_values_pick_the_id(
    tmp_path: Path,
) -> None:
    path = _table(
        tmp_path,
        {"policy": ["P1"], "variable": ["x"], "period": [0], "value": [1.0]},
    )

    assert the_id_column(_book(), read_expected_table(path)) == "contract"


def test_one_candidate_is_the_id(tmp_path: Path) -> None:
    path = _table(
        tmp_path,
        {"policy": ["2"], "variable": ["x"], "period": [0], "value": [1.0]},
    )
    book = pl.DataFrame({"policy_id": [1, 2], "age": [30, 30]})

    assert the_id_column(book, read_expected_table(path)) == "policy_id"


def test_two_candidates_that_both_hold_the_table_s_ids_are_refused(
    tmp_path: Path,
) -> None:
    path = _table(
        tmp_path,
        {"policy": ["1"], "variable": ["x"], "period": [0], "value": [1.0]},
    )
    book = pl.DataFrame({"policy_id": [1, 2], "row": [1, 2], "age": [30, 30]})

    with pytest.raises(ExpectedTableRefused, match=r"policy_id.*row|row.*policy_id"):
        the_id_column(book, read_expected_table(path))


def test_a_named_id_column_picks_between_two_candidates(tmp_path: Path) -> None:
    """A table that cannot say its id column, a csv, is told it by name.

    The csv form has no place to record the column, so where two columns could
    be the id the reader names one, as ``gspio grade --policy-id-column`` does.
    """
    path = _table(
        tmp_path,
        {"policy": ["1"], "variable": ["x"], "period": [0], "value": [1.0]},
    )
    book = pl.DataFrame({"policy_id": [1, 2], "row": [1, 2], "age": [30, 30]})

    assert the_id_column(book, read_expected_table(path), named="row") == "row"


def test_a_named_id_column_the_book_lacks_is_refused(tmp_path: Path) -> None:
    path = _table(
        tmp_path,
        {"policy": ["1"], "variable": ["x"], "period": [0], "value": [1.0]},
    )

    with pytest.raises(ExpectedTableRefused, match="policy_number"):
        the_id_column(_book(), read_expected_table(path), named="policy_number")


def test_a_named_id_column_that_disagrees_with_the_recorded_one_is_refused(
    tmp_path: Path,
) -> None:
    table = read_expected_table(_written(tmp_path, id_column="contract"))

    with pytest.raises(ExpectedTableRefused, match=r"contract.*policy_id"):
        the_id_column(_book(), table, named="policy_id")


def test_the_refusal_between_candidates_names_the_option(tmp_path: Path) -> None:
    path = _table(
        tmp_path,
        {"policy": ["1"], "variable": ["x"], "period": [0], "value": [1.0]},
    )
    book = pl.DataFrame({"policy_id": [1, 2], "row": [1, 2], "age": [30, 30]})

    with pytest.raises(ExpectedTableRefused, match="--policy-id-column"):
        the_id_column(book, read_expected_table(path))


def test_a_policy_the_book_lacks_is_refused_by_name(tmp_path: Path) -> None:
    from gaspatchio.grading import refuse_policies_the_book_lacks

    path = _table(
        tmp_path,
        {
            "policy": ["P1", "P9"],
            "variable": ["x", "x"],
            "period": [0, 0],
            "value": [1.0, 1.0],
        },
    )

    with pytest.raises(ExpectedTableRefused, match="P9"):
        refuse_policies_the_book_lacks(_book(), "contract", read_expected_table(path))


def test_a_single_column_marks_one_value_variables(tmp_path: Path) -> None:
    # One parquet column cannot hold a list and a float, so a timeline and a
    # one-value variable go in one table as lists, with `single` marking the
    # variables that hold one value for each policy.
    timelines = pl.DataFrame(
        {
            "policy": [1, 1],
            "variable": ["reserve", "sum_assured"],
            "value": [[1.0, 2.0], [100_000.0]],
            "single": [False, True],
        }
    )
    path = write_expected_table(
        timelines,
        tmp_path / "e.parquet",
        id_column="policy_id",
        source_policies=1,
        tool="t",
        tool_version="1",
        source_digest=None,
    )

    rows = pl.read_parquet(path).sort("variable", "period", nulls_last=True)
    assert rows["policy"].to_list() == ["1", "1", "1"]
    assert rows["period"].to_list() == [0, 1, None]


def test_an_infinite_expected_value_is_refused(tmp_path: Path) -> None:
    path = _table(
        tmp_path,
        {"policy": ["P1"], "variable": ["x"], "period": [0], "value": [float("inf")]},
        "t.parquet",
    )

    with pytest.raises(ExpectedTableRefused, match="no value"):
        read_expected_table(path)


def test_a_csv_with_text_for_a_value_is_refused(tmp_path: Path) -> None:
    path = _table(
        tmp_path,
        {"policy": ["P1"], "variable": ["x"], "period": [0], "value": ["high"]},
    )

    with pytest.raises(ExpectedTableRefused, match="numbers"):
        read_expected_table(path)


def _with_a_total(
    tmp_path: Path, name: str = "expected.parquet", **kwargs: object
) -> Path:
    # Own rows for two policies, and the book total of "claims" over them.
    own = pl.DataFrame(
        {
            "policy": ["P1", "P2"],
            "variable": ["claims", "claims"],
            "value": [[1.0, 2.0], [3.0, 4.0]],
        }
    )
    total = pl.DataFrame(
        {"policy": [None], "variable": ["claims"], "value": [[4.0, 6.0]]},
        schema={
            "policy": pl.String,
            "variable": pl.String,
            "value": pl.List(pl.Float64),
        },
    )
    return write_expected_table(
        [own, total],
        tmp_path / name,
        id_column="policy_id",
        source_policies=2,
        tool="the-tests",
        tool_version="1",
        source_digest=None,
        **kwargs,  # type: ignore[arg-type]
    )


def test_the_writer_writes_a_book_total_row(tmp_path: Path) -> None:
    rows = pl.read_parquet(_with_a_total(tmp_path))

    total = rows.filter(pl.col("policy").is_null()).sort("period")
    assert total["variable"].to_list() == ["claims", "claims"]
    assert total["period"].to_list() == [0, 1]
    assert total["value"].to_list() == [4.0, 6.0]
    assert rows.filter(pl.col("policy").is_not_null()).height == 4


def test_the_totals_count_rides_in_the_metadata(tmp_path: Path) -> None:
    counted = _with_a_total(tmp_path, totals_policies=2)
    metadata = pq.ParquetFile(counted).metadata.metadata or {}
    assert metadata[b"gaspatchio.expected.totals_policies"] == b"2"
    assert read_expected_table(counted).totals_policies == 2

    uncounted = _with_a_total(tmp_path, "none.parquet")
    metadata = pq.ParquetFile(uncounted).metadata.metadata or {}
    assert b"gaspatchio.expected.totals_policies" not in metadata
    assert read_expected_table(uncounted).totals_policies is None


def test_a_book_total_is_read_apart(tmp_path: Path) -> None:
    path = _table(
        tmp_path,
        {
            "policy": ["P1", None, None],
            "variable": ["x", "claims", "claims"],
            "period": [0, 0, 1],
            "value": [1.0, 10.0, 20.0],
        },
        "t.parquet",
    )

    table = read_expected_table(path)

    assert table.policies == frozenset({"P1"})
    assert table.variables == frozenset({"x", "claims"})
    assert table.has_totals
    assert sorted(table.totals.columns) == ["period", "value", "variable"]
    assert table.totals.select("variable", "period", "value").sort("period").rows() == [
        ("claims", 0, 10.0),
        ("claims", 1, 20.0),
    ]
    assert table.rows_for(["P1"]).height == 1


def test_a_table_without_totals_has_none(tmp_path: Path) -> None:
    table = read_expected_table(_written(tmp_path))

    assert not table.has_totals
    assert table.totals.height == 0


@pytest.mark.parametrize("name", ["t.csv", "t.parquet"])
def test_an_empty_policy_is_a_total(tmp_path: Path, name: str) -> None:
    path = _table(
        tmp_path,
        {
            "policy": ["P1", ""],
            "variable": ["x", "x"],
            "period": [0, 0],
            "value": [1.0, 5.0],
        },
        name,
    )

    table = read_expected_table(path)

    assert table.policies == frozenset({"P1"})
    assert table.totals["value"].to_list() == [5.0]
    assert table.rows_for([""]).height == 0


def test_the_policies_scales_leave_the_totals_out(tmp_path: Path) -> None:
    path = _table(
        tmp_path,
        {
            "policy": ["P1", "P2", None],
            "variable": ["v", "v", "v"],
            "period": [0, 0, 0],
            "value": [10.0, -4.0, 1_000.0],
        },
        "t.parquet",
    )

    assert read_expected_table(path).scales["v"] == 10.0


def test_a_duplicate_total_is_refused_naming_it(tmp_path: Path) -> None:
    path = _table(
        tmp_path,
        {
            "policy": [None, None, "P1"],
            "variable": ["claims", "claims", "claims"],
            "period": [4, 4, 4],
            "value": [1.0, 2.0, 1.0],
        },
        "t.parquet",
    )

    with pytest.raises(ExpectedTableRefused) as refused:
        read_expected_table(path)

    assert "book total, 'claims', period 4" in str(refused.value)


@pytest.mark.parametrize("states", [5, 2])
def test_a_count_that_differs_is_refused_naming_both(
    tmp_path: Path, states: int
) -> None:
    table = read_expected_table(_with_a_total(tmp_path, totals_policies=states))

    with pytest.raises(ExpectedTableRefused) as refused:
        refuse_totals_over_another_book(3, table)

    assert (
        f"The table's book totals cover {states:,} policies, and the policy data "
        "holds 3: the totals must be over the book given."
    ) in str(refused.value)


def test_a_count_that_matches_passes(tmp_path: Path) -> None:
    table = read_expected_table(_with_a_total(tmp_path, totals_policies=3))

    refuse_totals_over_another_book(3, table)


def test_a_count_on_a_table_without_totals_is_ignored(tmp_path: Path) -> None:
    path = write_expected_table(
        _timelines(),
        tmp_path / "e.parquet",
        id_column="policy_id",
        source_policies=2,
        tool="t",
        tool_version="1",
        source_digest=None,
        totals_policies=99,
    )

    refuse_totals_over_another_book(3, read_expected_table(path))


def test_a_count_that_is_not_stated_passes(tmp_path: Path) -> None:
    refuse_totals_over_another_book(
        3,
        read_expected_table(
            _with_a_total(tmp_path, "none.parquet", totals_policies=None)
        ),
    )


def test_a_table_of_totals_only_still_resolves_the_id_column(tmp_path: Path) -> None:
    only_totals = {
        "policy": [None],
        "variable": ["claims"],
        "period": [0],
        "value": [10.0],
    }
    recorded = read_expected_table(
        write_expected_table(
            pl.DataFrame(
                {"policy": [None], "variable": ["claims"], "value": [[10.0]]},
                schema={
                    "policy": pl.String,
                    "variable": pl.String,
                    "value": pl.List(pl.Float64),
                },
            ),
            tmp_path / "e.parquet",
            id_column="contract",
            source_policies=2,
            tool="t",
            tool_version="1",
            source_digest=None,
        )
    )
    unrecorded = read_expected_table(_table(tmp_path, only_totals))
    one_candidate = pl.DataFrame({"policy_id": [1, 2], "age": [30, 30]})

    assert recorded.policies == frozenset()
    assert the_id_column(_book(), recorded) == "contract"
    assert the_id_column(one_candidate, unrecorded) == "policy_id"


# --- a gap in a timeline: the source states nothing there (item 11) -----------


def _gapped(tmp_path: Path, value: list[float | None]) -> Path:
    return write_expected_table(
        pl.DataFrame(
            {"policy": ["P1"], "variable": ["claims"], "value": [value]},
            schema={
                "policy": pl.String,
                "variable": pl.String,
                "value": pl.List(pl.Float64),
            },
        ),
        tmp_path / "gapped.parquet",
        id_column="policy_id",
        source_policies=1,
        tool="t",
        tool_version="1",
        source_digest=None,
    )


def test_a_gap_in_a_timeline_writes_no_row_and_is_counted(tmp_path: Path) -> None:
    path = _gapped(tmp_path, [10.0, None, 30.0])

    rows = pl.read_parquet(path).sort("period")
    assert rows["period"].to_list() == [0, 2]
    assert rows["value"].to_list() == [10.0, 30.0]
    assert pl.read_parquet_metadata(path)["gaspatchio.expected.not_stated"] == "1"
    assert read_expected_table(path).not_stated == 1


def test_a_late_start_keeps_its_periods(tmp_path: Path) -> None:
    rows = pl.read_parquet(_gapped(tmp_path, [None, None, 5.0]))

    assert rows["period"].to_list() == [2]


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_a_broken_number_in_a_timeline_is_still_refused(
    tmp_path: Path, bad: float
) -> None:
    with pytest.raises(ExpectedTableRefused, match="no value"):
        _gapped(tmp_path, [1.0, bad])


def test_a_timeline_that_is_not_there_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ExpectedTableRefused, match="P1"):
        write_expected_table(
            pl.DataFrame(
                {"policy": ["P1"], "variable": ["claims"], "value": [None]},
                schema={
                    "policy": pl.String,
                    "variable": pl.String,
                    "value": pl.List(pl.Float64),
                },
            ),
            tmp_path / "none.parquet",
            id_column="policy_id",
            source_policies=1,
            tool="t",
            tool_version="1",
            source_digest=None,
        )


def test_a_one_value_variable_with_no_value_is_still_refused(tmp_path: Path) -> None:
    with pytest.raises(ExpectedTableRefused, match="no value"):
        write_expected_table(
            pl.DataFrame(
                {"policy": ["P1"], "variable": ["pv"], "value": [None]},
                schema={
                    "policy": pl.String,
                    "variable": pl.String,
                    "value": pl.Float64,
                },
            ),
            tmp_path / "pv.parquet",
            id_column="policy_id",
            source_policies=1,
            tool="t",
            tool_version="1",
            source_digest=None,
        )


def test_a_table_without_gaps_states_none(tmp_path: Path) -> None:
    path = _written(tmp_path)

    assert "gaspatchio.expected.not_stated" not in pl.read_parquet_metadata(path)
    assert read_expected_table(path).not_stated == 0
