# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""``gspio run --aggregate`` folds the book into totals and writes no rows.

When the deliverable is a total, a per-period vector or a tail metric, the
per-policy file is not needed: the run folds each batch into the aggregators
a JSON file names and writes their record -- the one ``run_aggregated``'s
``audit=`` writes -- holding about one batch of values at a time.
"""

from __future__ import annotations

import json
import textwrap
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest
from typer.testing import CliRunner

from gaspatchio.cli import app
from gaspatchio.runner import load_model_from_path
from gaspatchio.scenarios import parse_aggregations, run_aggregated

if TYPE_CHECKING:
    from pathlib import Path

    from click.testing import Result

runner = CliRunner()

_PROJECTION = """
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
        af.claims = af.sum_assured * af.q * af.inforce
        af.premium = af.sum_assured * 0.002
        return af
"""

_SHARE_OF_THE_BOOK = """
    def main(af):
        af.share = af.sum_assured / af.sum_assured.polars_native().sum()
        return af
"""

_SPEC: list[dict[str, Any]] = [
    {"kind": "Sum", "alias": "premiums", "column": "premium"},
    {"kind": "PeriodSum", "alias": "claims_by_month", "column": "claims"},
    {"kind": "Sum", "alias": "premiums_by_band", "column": "premium", "over": "band"},
]


def _book() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "policy_id": [1, 2, 3, 4, 5, 6, 7],
            "sum_assured": [
                100_000.0,
                250_000.0,
                80_000.0,
                500_000.0,
                120_000.0,
                60_000.0,
                40_000.0,
            ],
            "band": ["A", "B", "A", "B", "A", "B", "A"],
        }
    )


def _files(tmp_path: Path, model: str, spec: object = _SPEC) -> tuple[Path, Path, Path]:
    code = tmp_path / "model.py"
    code.write_text(textwrap.dedent(model))
    points = tmp_path / "model-points.parquet"
    _book().write_parquet(points)
    aggs = tmp_path / "aggs.json"
    aggs.write_text(json.dumps(spec))
    return code, points, aggs


def _run(code: Path, points: Path, *options: str) -> Result:
    return runner.invoke(app, ["run", str(code), str(points), *options])


def _outputs(record: Path) -> dict[str, Any]:
    return json.loads(record.read_text())["aggregator_outputs"]


def _in_python(code: Path, points: Path, tmp_path: Path) -> dict[str, Any]:
    """Return the totals run_aggregated gives over the whole book, from its record."""
    record = tmp_path / "python.audit.json"
    run_aggregated(
        load_model_from_path(code, "main"),
        pl.read_parquet(points),
        parse_aggregations(_SPEC),
        batch_size=100,
        audit=record,
    )
    return _outputs(record)


def _close(left: object, right: object) -> bool:
    """Say whether two totals agree, to the reassociation of a sum over batches."""
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True) or (
        left == pytest.approx(right, rel=1e-12)
    )


@pytest.mark.parametrize("batch_size", ["2", "3", "auto"])
def test_the_totals_are_the_whole_book_s(tmp_path: Path, batch_size: str) -> None:
    code, points, aggs = _files(tmp_path, _PROJECTION)
    totals = tmp_path / "totals.json"

    ran = _run(
        code,
        points,
        "--aggregate",
        str(aggs),
        "-o",
        str(totals),
        "--batch-size",
        batch_size,
    )

    assert ran.exit_code == 0, ran.output
    folded, expected = _outputs(totals), _in_python(code, points, tmp_path)
    assert set(folded) == {"premiums", "claims_by_month", "premiums_by_band"}
    assert folded["premiums"] == pytest.approx(expected["premiums"], rel=1e-12)
    assert folded["claims_by_month"] == pytest.approx(
        expected["claims_by_month"], rel=1e-12
    )
    assert _close(folded["premiums_by_band"], expected["premiums_by_band"])


def test_the_totals_file_holds_no_policy_s_row(tmp_path: Path) -> None:
    code, points, aggs = _files(tmp_path, _PROJECTION)
    totals = tmp_path / "totals.json"

    ran = _run(code, points, "--aggregate", str(aggs), "-o", str(totals))

    assert ran.exit_code == 0, ran.output
    record = json.loads(totals.read_text())
    assert record["run_metadata"]["n_policies"] == 7
    assert record["run_metadata"]["n_periods"] == 25
    assert sorted(path.name for path in tmp_path.iterdir() if path.is_file()) == [
        "aggs.json",
        "model-points.parquet",
        "model.py",
        "totals.json",
    ]


def test_a_read_across_rows_folds_the_whole_book_and_says_so(tmp_path: Path) -> None:
    spec = [{"kind": "Sum", "alias": "shares", "column": "share"}]
    code, points, aggs = _files(tmp_path, _SHARE_OF_THE_BOOK, spec)
    totals = tmp_path / "totals.json"

    ran = _run(
        code, points, "--aggregate", str(aggs), "-o", str(totals), "--batch-size", "2"
    )

    assert ran.exit_code == 0, ran.output
    assert "ran as one batch" in " ".join(ran.output.replace("│", " ").split())
    assert _outputs(totals)["shares"] == pytest.approx(1.0, rel=1e-12)


def test_aggregate_without_a_totals_file_is_refused(tmp_path: Path) -> None:
    code, points, aggs = _files(tmp_path, _PROJECTION)

    ran = _run(code, points, "--aggregate", str(aggs))

    assert ran.exit_code != 0
    assert "give -o FILE" in " ".join(ran.output.replace("│", " ").split())


def test_aggregate_beside_every_node_is_refused(tmp_path: Path) -> None:
    code, points, aggs = _files(tmp_path, _PROJECTION)

    ran = _run(
        code,
        points,
        "--aggregate",
        str(aggs),
        "--every-node",
        "-o",
        str(tmp_path / "totals.json"),
    )

    assert ran.exit_code != 0
    assert "--every-node" in ran.output
    assert not (tmp_path / "totals.json").exists()


def test_an_unreadable_aggregator_file_is_refused_before_the_model_runs(
    tmp_path: Path,
) -> None:
    code, points, aggs = _files(tmp_path, _PROJECTION, {"premiums": {"kind": "Sum"}})
    totals = tmp_path / "totals.json"

    ran = _run(code, points, "--aggregate", str(aggs), "-o", str(totals))

    assert ran.exit_code != 0
    assert "could not be read as a list of aggregators" in " ".join(
        ran.output.replace("│", " ").split()
    )
    assert not totals.exists()


def test_align_without_aggregate_is_refused(tmp_path: Path) -> None:
    code, points, _ = _files(tmp_path, _PROJECTION)

    ran = _run(code, points, "--align", "duration", "-o", str(tmp_path / "out.parquet"))

    assert ran.exit_code != 0
    assert "--aggregate" in ran.output


_FROM_EACH_INCEPTION = """
    import datetime

    import polars as pl

    from gaspatchio.schedule._schedule import Schedule


    def main(af):
        af = af.with_columns(
            pl.date(2020, 1, 1).alias("policy_inception")
        )
        af = af.projection.set(
            schedule=Schedule.from_inception(
                inception_column="policy_inception", n_periods=6, frequency="1M"
            )
        )
        af.premium = af.sum_assured * 0.002
        return af
"""


def test_periods_from_each_inception_are_refused_unless_folded_by_duration(
    tmp_path: Path,
) -> None:
    # Period 3 is each policy's third month, not one calendar month: summed
    # across policies by index it is a total no one asked for.
    spec = [{"kind": "Sum", "alias": "premiums", "column": "premium"}]
    code, points, aggs = _files(tmp_path, _FROM_EACH_INCEPTION, spec)
    totals = tmp_path / "totals.json"

    refused = _run(code, points, "--aggregate", str(aggs), "-o", str(totals))

    assert refused.exit_code == 1, refused.output
    assert "DURATION" in refused.output
    assert not totals.exists()

    by_duration = _run(
        code,
        points,
        "--aggregate",
        str(aggs),
        "-o",
        str(totals),
        "--align",
        "duration",
    )

    assert by_duration.exit_code == 0, by_duration.output
    assert _outputs(totals)["premiums"] == pytest.approx(0.002 * 1_150_000.0)


def test_the_record_names_the_batch_size_the_run_was_given(tmp_path: Path) -> None:
    # Seven policies at up to five a batch run as three and four, but the
    # size the run was given is five, as run_aggregated records its own.
    code, points, aggs = _files(tmp_path, _PROJECTION)
    totals = tmp_path / "totals.json"

    ran = _run(
        code, points, "--aggregate", str(aggs), "-o", str(totals), "--batch-size", "5"
    )

    assert ran.exit_code == 0, ran.output
    assert json.loads(totals.read_text())["run_metadata"]["batch_size"] == 5


def test_a_book_folded_whole_records_the_book_s_size(tmp_path: Path) -> None:
    code, points, aggs = _files(tmp_path, _PROJECTION)
    totals = tmp_path / "totals.json"

    ran = _run(
        code, points, "--aggregate", str(aggs), "-o", str(totals), "--batch-size", "50"
    )

    assert ran.exit_code == 0, ran.output
    assert json.loads(totals.read_text())["run_metadata"]["batch_size"] == 7


def test_an_aggregator_over_a_column_the_model_lacks_is_refused_in_a_sentence(
    tmp_path: Path,
) -> None:
    spec = [{"kind": "Sum", "alias": "nothing", "column": "no_such_column"}]
    code, points, aggs = _files(tmp_path, _PROJECTION, spec)
    totals = tmp_path / "totals.json"

    ran = _run(code, points, "--aggregate", str(aggs), "-o", str(totals))

    assert ran.exit_code == 1
    assert "no_such_column" in ran.output
    assert "Traceback" not in ran.output
    assert ran.exception is None or isinstance(ran.exception, SystemExit)
    assert not totals.exists()


def test_two_aggregators_of_one_alias_are_refused_before_the_model_runs(
    tmp_path: Path,
) -> None:
    spec = [
        {"kind": "Sum", "alias": "total", "column": "premium"},
        {"kind": "Sum", "alias": "total", "column": "claims"},
    ]
    code, points, aggs = _files(
        tmp_path, "def main(af):\n    raise SystemError\n", spec
    )

    ran = _run(code, points, "--aggregate", str(aggs), "-o", str(tmp_path / "t.json"))

    assert ran.exit_code == 2, ran.output
    assert "unique" in ran.output
