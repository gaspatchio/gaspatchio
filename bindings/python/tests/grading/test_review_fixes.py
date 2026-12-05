# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""What the whole-branch review of increment 1 found, each pinned.

Paths that crashed and read as NO, a JSON answer a model's print lost,
memory a large table or a wide batch would need, and first lines that said
less, or other, than the ruled text.
"""

from __future__ import annotations

import json
import math
import re
from textwrap import dedent
from pathlib import Path

import numpy as np
import polars as pl
import pytest
from typer.testing import CliRunner

from gaspatchio._cli_contract import Status
from gaspatchio.cli import app
from gaspatchio.grading import (
    ExpectedTableRefused,
    read_expected_table,
    write_expected_table,
)
from gaspatchio.grading import _delivery, _expected, _rule
from gaspatchio.grading._delivery import GradeTotals, Grading, OutputRefused
from gaspatchio.grading._report import GradeReport, breadth_of, grade_report
from gaspatchio.grading._rule import Aggregate, Compared, compare
from gaspatchio.runner import ModelRunConfig, run_model_in_batches

runner = CliRunner()

_MODEL = """
    def main(af):
        af.doubled = af.sum_assured * 2.0
        return af
"""


def _files(tmp_path: Path, model: str = _MODEL, n: int = 3) -> tuple[str, str]:
    code = tmp_path / "model.py"
    code.write_text(dedent(model))
    book = tmp_path / "book.parquet"
    pl.DataFrame(
        {
            "policy_id": list(range(1, n + 1)),
            "sum_assured": [100.0 * i for i in range(1, n + 1)],
        }
    ).write_parquet(book)
    return str(code), str(book)


def _expected_table(
    tmp_path: Path, values: list[float], variable: str = "doubled"
) -> str:
    return str(
        write_expected_table(
            pl.DataFrame(
                {
                    "policy": list(range(1, len(values) + 1)),
                    "variable": [variable] * len(values),
                    "value": values,
                }
            ),
            tmp_path / "expected.parquet",
            id_column="policy_id",
            source_policies=len(values),
            tool="tests",
            tool_version="1",
            source_digest=None,
        )
    )


# --- I1: what could not run or be read answers as such ----------------------


@pytest.mark.parametrize(
    "model",
    ["def main(af:\n", "import no_such_module\n", "x = 1\n"],
    ids=["syntax", "import", "no-main"],
)
def test_a_model_that_cannot_be_loaded_is_a_model_that_did_not_run(
    tmp_path: Path, model: str
) -> None:
    code, book = _files(tmp_path, model)

    with_table = runner.invoke(
        app,
        [
            "grade",
            code,
            book,
            "--expected",
            _expected_table(tmp_path, [200.0, 400.0, 600.0]),
        ],
    )
    without = runner.invoke(app, ["grade", code, book])

    assert with_table.exit_code == Status.FINDING, with_table.output
    assert with_table.stdout.startswith("NO  the model did not run: ")
    assert without.exit_code == Status.UNDECIDED, without.output
    assert without.stdout.startswith(
        "NOT SHOWN  the numbers were not compared: the model"
    )


def test_policy_data_that_cannot_be_read_is_no_answer(tmp_path: Path) -> None:
    code, _ = _files(tmp_path)
    broken = tmp_path / "broken.parquet"
    broken.write_text("not a parquet file")

    result = runner.invoke(app, ["grade", code, str(broken)])

    assert result.exit_code == Status.NO_ANSWER, result.output
    assert "broken.parquet" in result.stderr


def test_a_variable_the_model_gives_as_text_is_refused_by_name(tmp_path: Path) -> None:
    code, book = _files(
        tmp_path,
        """
        def main(af):
            af.label = af.sum_assured.to_text()
            return af
        """,
    )

    result = runner.invoke(
        app,
        [
            "grade",
            code,
            book,
            "--expected",
            _expected_table(tmp_path, [1.0, 2.0, 3.0], "label"),
        ],
    )

    assert result.exit_code == Status.NO_ANSWER, result.output
    assert "label" in result.stderr


# --- I2: one JSON document, whatever the model prints -------------------------


def test_json_keeps_its_answer_when_the_model_prints(tmp_path: Path) -> None:
    code, book = _files(
        tmp_path,
        """
        def main(af):
            print("hello from the model")
            af.doubled = af.sum_assured * 2.0
            return af
        """,
    )

    result = runner.invoke(
        app,
        [
            "grade",
            code,
            book,
            "--expected",
            _expected_table(tmp_path, [200.0, 450.0, 600.0]),
            "--json",
        ],
    )

    document = json.loads(result.stdout)
    assert document["answer"] == "no"
    assert document["status"] == Status.FINDING
    assert set(document["themes"]) == {"numbers", "idiom", "speed", "audit"}


# --- I3: the duplicate check holds a slice of the table, not all of it --------


def test_a_duplicate_is_found_however_the_table_is_sliced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_expected, "_ROWS_A_SLICE", 2)
    path = tmp_path / "t.parquet"
    pl.DataFrame(
        {
            "policy": ["P1", "P2", "P3", "P4", "P1"],
            "variable": ["x"] * 5,
            "period": [0, 0, 0, 0, 0],
            "value": [1.0] * 5,
        }
    ).write_parquet(path)

    with pytest.raises(ExpectedTableRefused, match=r"policy 'P1'"):
        read_expected_table(path)


# --- I4: a batch is compared a slice of its policies at a time ----------------


def _config(tmp_path: Path, n: int) -> ModelRunConfig:
    code, _ = _files(tmp_path, n=n)
    del code
    (tmp_path / "model-points.parquet").write_bytes(
        (tmp_path / "book.parquet").read_bytes()
    )
    return ModelRunConfig(directory=tmp_path, mode="optimize")


def test_a_batch_compared_in_slices_counts_as_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(tmp_path, 9)
    table = read_expected_table(
        _expected_table(tmp_path, [200.0 * i for i in range(1, 10)])  # type: ignore[arg-type]
        if False
        else write_expected_table(
            pl.DataFrame(
                {
                    "policy": list(range(1, 10)),
                    "variable": ["doubled"] * 9,
                    "value": [200.0 * i for i in range(1, 10)],
                }
            ),
            tmp_path / "e.parquet",
            id_column="policy_id",
            source_policies=9,
            tool="t",
            tool_version="1",
            source_digest=None,
        )
    )
    monkeypatch.setattr(_delivery, "_POLICIES_A_SLICE", 2)
    grading = Grading(table, "policy_id")

    run_model_in_batches(config, batch_size=100, deliver=grading)

    assert grading.result().match == 9


def test_only_the_policies_the_table_holds_are_exploded(tmp_path: Path) -> None:
    config = _config(tmp_path, 6)
    table = read_expected_table(
        write_expected_table(
            pl.DataFrame({"policy": [2], "variable": ["doubled"], "value": [400.0]}),
            tmp_path / "e.parquet",
            id_column="policy_id",
            source_policies=6,
            tool="t",
            tool_version="1",
            source_digest=None,
        )
    )
    exploded: list[int] = []
    reshape = _delivery._long

    def counted(
        output: pl.DataFrame, variable: str, rows: pl.DataFrame
    ) -> pl.DataFrame:
        exploded.append(output.height)
        return reshape(output, variable, rows)

    import gaspatchio.grading._delivery as delivery  # noqa: PLC0415

    delivery._long = counted  # type: ignore[assignment]
    try:
        grading = Grading(table, "policy_id")
        run_model_in_batches(config, batch_size=100, deliver=grading)
    finally:
        delivery._long = reshape  # type: ignore[assignment]

    assert exploded == [1]


def test_a_seed_s_peak_counts_its_rehearsal(tmp_path: Path) -> None:
    # A rehearsal that compares a seed holds memory the run alone does not,
    # and the batches were sized without it.
    from gaspatchio import runner as runner_module
    from gaspatchio.scenarios._batch import process_rss_bytes

    config = _config(tmp_path, 60)
    book = pl.read_parquet(tmp_path / "model-points.parquet")
    model_func = runner_module.load_model_from_path(tmp_path / "model.py", "main")
    held: list[np.ndarray] = []

    def heavy(rows: pl.DataFrame) -> None:
        del rows
        block = np.ones(64 * 2**20 // 8)
        held.append(block)
        held.clear()

    seed = runner_module._a_seed(
        config, book, model_func, 25, process_rss_bytes(), rehearse=heavy
    )

    assert seed is not None
    if seed.exact:
        assert seed.peak_bytes >= 60 * 2**20


# --- I5, I6, I7, M3, M4: the report says what the ruling says ---------------


def _totals(joined: pl.DataFrame, policies: int) -> GradeTotals:
    compared = compare(joined, {"v": 1_000.0})
    return GradeTotals(
        match=compared.match,
        within=compared.within,
        over=compared.over,
        missing=compared.missing,
        non_matches=compared.non_matches,
        policy_failures=compared.policy_failures,
        by_variable=compared.by_variable,
        aggregate=Compared.nothing(),
        compared_ids=frozenset(str(i) for i in range(policies)),
        variables=frozenset({"v"}),
        output_columns=3,
    )


def _joined(
    expected: list[float], model: list[float | None], policies: list[str]
) -> pl.DataFrame:
    return pl.DataFrame(
        {
            "policy": policies,
            "variable": ["v"] * len(expected),
            "period": [0] * len(expected),
            "expected": expected,
            "model": model,
        },
        schema_overrides={"model": pl.Float64, "period": pl.Int64},
    )


def _report(totals: GradeTotals, *, in_source: int) -> object:
    return grade_report(
        totals,
        expected_given=True,
        source_policies=in_source,
        source_tool="t 1",
        policies_in_data=in_source,
        model_failure=None,
        breadth=breadth_of(
            pl.DataFrame({"policy_id": [0]}), "policy_id", totals.compared_ids
        ),
    )


def test_a_first_line_on_values_not_all_equal_never_says_100_pc() -> None:
    # The value close and not equal now decides (ruled 2026-11-29), so the
    # first line is a NO; its share is still rounded down (ruled 2026-11-16).
    n = 3_000
    expected = [1_000.0] * n
    model: list[float | None] = [1_000.0] * (n - 1) + [1_001.0]
    totals = _totals(_joined(expected, model, [str(i) for i in range(n)]), n)

    first = _report(totals, in_source=n).first_line()  # type: ignore[attr-defined]

    assert first.startswith("NO")
    assert "100.0%" not in first
    assert "99.9% of values match to rounding" in first


def test_policy_totals_over_tolerance_are_one_finding_with_a_count() -> None:
    n = 50
    totals = _totals(
        _joined([1_000.0] * n, [1_020.0] * n, [str(i) for i in range(n)]), n
    )

    found = [
        f
        for f in _report(totals, in_source=n).document()["findings"]
        if f["code"] == "N2"
    ]  # type: ignore[attr-defined]

    assert len(found) == 1
    assert found[0]["count"] == n


def test_a_policy_total_on_a_source_near_zero_is_said_in_words_not_digits() -> None:
    # A tail whose source values sum to almost nothing makes the share of
    # the summed difference astronomically large; printed as a percentage
    # it ran to about 130 digits.
    totals = _totals(_joined([1e-120] * 4, [1.0] * 4, ["0"] * 4), 1)

    (found,) = [
        f
        for f in _report(totals, in_source=1).document()["findings"]  # type: ignore[attr-defined]
        if f["code"] == "N2"
    ]

    assert "more than ten times the source's values" in found["message"]
    assert len(found["message"]) < 200


def test_the_docs_name_the_json_answer_values_the_report_writes() -> None:
    # Two test harnesses compared grade.json's answer with "YES" and broke:
    # the docs showed only the first line's capitals.
    # The module defers its annotations, so read the Literal's text.
    values = re.findall(r"'(\w+)'", GradeReport.__annotations__["answer"])
    docs = (Path(__file__).parents[2] / "docs" / "cli-grade-command.md").read_text()
    (line,) = [
        paragraph
        for paragraph in docs.split("\n\n")
        if "`answer` is the same word in lower case" in paragraph
    ]

    assert set(values) == {"yes", "no", "not_shown"}
    for value in values:
        assert f'`"{value}"`' in line


def test_the_json_is_strict_json() -> None:
    totals = _totals(_joined([0.0, 1_000.0], [math.nan, math.inf], ["0", "1"]), 2)

    document = _report(totals, in_source=2).document()  # type: ignore[attr-defined]

    json.dumps(document, allow_nan=False, default=str)


def test_one_policy_of_one_is_said_as_ruled() -> None:
    totals = _totals(_joined([1_000.0], [1_000.0], ["0"]), 1)

    assert "on 1 of 1 policies" in _report(totals, in_source=1).first_line()  # type: ignore[attr-defined]


def test_the_first_finding_is_named_however_many_values_are_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(_delivery, "KEPT", 2)
    table = read_expected_table(
        write_expected_table(
            pl.DataFrame(
                {
                    "policy": [1, 2, 3, 4],
                    "variable": ["doubled"] * 4,
                    "value": [200.0, 999.0, 600.0, 800.0],
                }
            ),
            tmp_path / "e.parquet",
            id_column="policy_id",
            source_policies=4,
            tool="t",
            tool_version="1",
            source_digest=None,
        )
    )
    grading = Grading(table, "policy_id")
    grading.restart()
    joined = _joined(
        [200.0, 999.0, 600.0, 800.0], [None, 400.0, None, None], ["1", "2", "3", "4"]
    )
    joined = joined.with_columns(pl.lit("doubled").alias("variable"))
    grading._add(joined)  # noqa: SLF001 -- the delivery's own fold

    report = _report(grading.result(), in_source=4)

    assert "doubled, policy 2" in report.first_line()  # type: ignore[attr-defined]


# --- M1: an id repeated across batches is refused as one repeated in a batch --


def test_an_id_repeated_in_another_batch_is_refused(tmp_path: Path) -> None:
    config = _config(tmp_path, 4)
    (tmp_path / "model.py").write_text(
        dedent(
            """
            def main(af):
                af.policy_id = (af.policy_id - 1) % 2 + 1
                af.doubled = af.sum_assured * 2.0
                return af
            """
        )
    )
    table = read_expected_table(
        write_expected_table(
            pl.DataFrame(
                {"policy": [1, 2], "variable": ["doubled"] * 2, "value": [200.0, 400.0]}
            ),
            tmp_path / "e.parquet",
            id_column="policy_id",
            source_policies=4,
            tool="t",
            tool_version="1",
            source_digest=None,
        )
    )

    with pytest.raises(OutputRefused, match="more than once"):
        run_model_in_batches(config, batch_size=2, deliver=Grading(table, "policy_id"))


# --- M2: the aggregate's line of zeros takes the table's scale ----------------


def test_a_book_total_that_sums_to_zero_is_held_to_the_table_s_scale() -> None:
    aggregate = Aggregate({"v": 100.1})
    aggregate.add(_joined([100.1], [100.1 + 1e-9], ["1"]))
    aggregate.add(_joined([-100.1], [-100.1], ["2"]))

    assert aggregate.check().over == 0


# --- after acceptance: the lines most readers see -------------------------------


def test_one_policy_with_no_count_is_said_in_the_singular() -> None:
    totals = _totals(_joined([1_000.0], [1_000.0], ["0"]), 1)
    report = grade_report(
        totals,
        expected_given=True,
        source_policies=None,
        source_tool=None,
        policies_in_data=1,
        model_failure=None,
        breadth=breadth_of(
            pl.DataFrame({"policy_id": [0]}), "policy_id", totals.compared_ids
        ),
    )

    assert "on 1 policy compared, source count not stated" in report.first_line()


def test_a_policy_s_leaning_total_claims_nothing_of_its_single_values() -> None:
    # N2 often fires beside N1 on the same line, so it cannot say that no
    # single value shows the bias.
    n = 5
    totals = _totals(
        _joined([1_000.0] * n, [1_020.0] * n, [str(i) for i in range(n)]), n
    )

    found = [
        f
        for f in _report(totals, in_source=n).document()["findings"]
        if f["code"] == "N2"
    ]  # type: ignore[attr-defined]

    assert "no single value" not in found[0]["message"]


def test_the_floor_is_the_variable_s_own_largest_value_on_the_policy() -> None:
    # A claim of 10 against 12 is over: its floor is 1% of the policy's
    # largest claim (100), not of its reserve (1,000,000), and the docs say so.
    joined = pl.DataFrame(
        {
            "policy": ["A"] * 4,
            "variable": ["claims", "claims", "reserve", "reserve"],
            "period": [0, 1, 0, 1],
            "expected": [10.0, 100.0, 1_000_000.0, 990_000.0],
            "model": [12.0, 100.0, 1_000_000.0, 990_000.0],
        }
    )

    found = compare(joined, {"claims": 100.0, "reserve": 1_000_000.0})

    assert found.over == 1
    docs = (Path(__file__).parents[2] / "docs" / "cli-grade-command.md").read_text()
    assert "largest value of the same variable on its policy's timeline" in " ".join(
        docs.split()
    )


def test_the_docs_name_each_field_of_the_json_values_list() -> None:
    docs = (Path(__file__).parents[2] / "docs" / "cli-grade-command.md").read_text()
    (said,) = [p for p in docs.split("\n\n") if p.startswith("Its `values` list")]
    for name in (*_rule._NON_MATCH_COLUMNS, "non_matches", "non_matches_listed"):
        assert f"`{name}`" in said, name
    assert f"{_delivery.KEPT:,}" in said
    # A close value fails too (ruled 2026-11-29): class tells the kinds apart.
    assert "Every entry fails" in " ".join(said.split())
