# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""``gspio grade MODEL POLICY_DATA --expected TABLE``: the command itself.

It runs the model once, in batches, compares the output to the table and
answers on its first line: exit 0 for YES, 1 for NO, 4 for NOT SHOWN, and
2 where an input cannot be read or the table is refused.
"""

from __future__ import annotations

import json
from textwrap import dedent
from typing import TYPE_CHECKING

import polars as pl
import pytest
from typer.testing import CliRunner

from gaspatchio._cli_contract import Status
from gaspatchio.cli import app
from gaspatchio.grading import write_expected_table

if TYPE_CHECKING:
    from pathlib import Path


runner = CliRunner()

_MODEL = """
    def main(af):
        af.doubled = af.sum_assured * 2.0
        return af
"""

_RAISES = """
    def main(af):
        raise ZeroDivisionError("division by zero")
"""


def _files(tmp_path: Path, model: str = _MODEL) -> tuple[str, str]:
    code = tmp_path / "model.py"
    code.write_text(dedent(model))
    book = tmp_path / "book.parquet"
    pl.DataFrame(
        {"policy_id": [1, 2, 3], "sum_assured": [100.0, 200.0, 300.0]}
    ).write_parquet(book)
    return str(code), str(book)


def _expected(
    tmp_path: Path, doubled: list[float], *, policies: list[int] | None = None
) -> str:
    ids = policies or [1, 2, 3]
    path = write_expected_table(
        pl.DataFrame(
            {"policy": ids, "variable": ["doubled"] * len(ids), "value": doubled}
        ),
        tmp_path / "expected.parquet",
        id_column="policy_id",
        source_policies=3,
        tool="tests",
        tool_version="1",
        source_digest=None,
    )
    return str(path)


def _csv(tmp_path: Path, rows: dict[str, list[object]]) -> str:
    path = tmp_path / "expected.csv"
    pl.DataFrame(rows, strict=False).write_csv(path)
    return str(path)


def _first(result: object) -> str:
    return result.stdout.splitlines()[0]  # type: ignore[attr-defined]


def test_a_model_that_reconciles_exits_0_with_yes(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        [
            "grade",
            *_files(tmp_path),
            "--expected",
            _expected(tmp_path, [200.0, 400.0, 600.0]),
        ],
    )

    assert result.exit_code == Status.ANSWERED, result.output
    assert _first(result).startswith("YES  reconciles to its source on 3 of 3 policies")


def _two_ids(tmp_path: Path) -> tuple[str, str]:
    code = tmp_path / "model.py"
    code.write_text(dedent(_MODEL))
    book = tmp_path / "book.parquet"
    pl.DataFrame(
        {
            "policy_id": [1, 2, 3],
            "row": [1, 2, 3],
            "sum_assured": [100.0, 200.0, 300.0],
        }
    ).write_parquet(book)
    return str(code), str(book)


def test_a_csv_over_two_candidate_ids_is_graded_with_policy_id_column(
    tmp_path: Path,
) -> None:
    """The csv form names no id column; the option names it on the command line."""
    table = _csv(
        tmp_path,
        {
            "policy": [1, 2, 3],
            "variable": ["doubled"] * 3,
            "period": [None, None, None],
            "value": [200.0, 400.0, 600.0],
        },
    )

    refused = runner.invoke(app, ["grade", *_two_ids(tmp_path), "--expected", table])
    graded = runner.invoke(
        app,
        [
            "grade",
            *_two_ids(tmp_path),
            "--expected",
            table,
            "--policy-id-column",
            "policy_id",
        ],
    )

    assert refused.exit_code == Status.NO_ANSWER, refused.output
    assert "--policy-id-column" in refused.output
    assert graded.exit_code == Status.ANSWERED, graded.output
    assert _first(graded).startswith("YES  ")


def test_a_wrong_value_exits_1_naming_where(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        [
            "grade",
            *_files(tmp_path),
            "--expected",
            _expected(tmp_path, [200.0, 450.0, 600.0]),
        ],
    )

    assert result.exit_code == Status.FINDING, result.output
    assert _first(result).startswith("NO  ")
    assert "doubled, policy 2" in _first(result)


def test_no_table_exits_4_with_every_theme_line(tmp_path: Path) -> None:
    result = runner.invoke(app, ["grade", *_files(tmp_path)])

    assert result.exit_code == Status.UNDECIDED, result.output
    assert _first(result).startswith("NOT SHOWN")
    themes = {line.split()[0] for line in result.stdout.splitlines() if line.strip()}
    assert {"numbers", "idiom", "speed", "audit"} <= themes


def test_a_model_that_raises_is_no_with_a_table(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        [
            "grade",
            *_files(tmp_path, _RAISES),
            "--expected",
            _expected(tmp_path, [200.0, 400.0, 600.0]),
        ],
    )

    assert result.exit_code == Status.FINDING, result.output
    assert "ZeroDivisionError" in _first(result) or "division by zero" in _first(result)


def test_a_model_that_raises_is_not_shown_without_a_table(tmp_path: Path) -> None:
    result = runner.invoke(app, ["grade", *_files(tmp_path, _RAISES)])

    assert result.exit_code == Status.UNDECIDED, result.output
    assert _first(result).startswith("NOT SHOWN")


def test_a_table_with_no_rows_exits_2(tmp_path: Path) -> None:
    table = _csv(tmp_path, {"policy": [], "variable": [], "period": [], "value": []})

    result = runner.invoke(app, ["grade", *_files(tmp_path), "--expected", table])

    assert result.exit_code == Status.NO_ANSWER, result.output
    assert "no rows" in result.stderr


def test_a_duplicate_row_exits_2_naming_it(tmp_path: Path) -> None:
    table = _csv(
        tmp_path,
        {
            "policy": [1, 1],
            "variable": ["doubled", "doubled"],
            "period": [None, None],
            "value": [200.0, 200.0],
        },
    )

    result = runner.invoke(app, ["grade", *_files(tmp_path), "--expected", table])

    assert result.exit_code == Status.NO_ANSWER, result.output
    assert "policy '1', 'doubled'" in " ".join(result.stderr.split())


def test_an_unknown_policy_exits_2_naming_it(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        [
            "grade",
            *_files(tmp_path),
            "--expected",
            _expected(tmp_path, [200.0, 1.0], policies=[1, 9]),
        ],
    )

    assert result.exit_code == Status.NO_ANSWER, result.output
    assert "'9'" in result.stderr


def test_json_is_one_document_with_the_answer(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        [
            "grade",
            *_files(tmp_path),
            "--expected",
            _expected(tmp_path, [200.0, 450.0, 600.0]),
            "--json",
        ],
    )

    document = json.loads(result.stdout)
    assert result.exit_code == Status.FINDING
    assert document["answer"] == "no"
    assert document["status"] == Status.FINDING
    assert set(document["themes"]) == {"numbers", "idiom", "speed", "audit"}


def test_o_stores_the_document(tmp_path: Path) -> None:
    out = tmp_path / "grade.json"

    result = runner.invoke(
        app,
        [
            "grade",
            *_files(tmp_path),
            "--expected",
            _expected(tmp_path, [200.0, 400.0, 600.0]),
            "-o",
            str(out),
        ],
    )

    assert result.exit_code == Status.ANSWERED, result.output
    assert json.loads(out.read_text())["answer"] == "yes"


# --- book totals --------------------------------------------------------------


def _totals(tmp_path: Path, total: float, *, covers: int | None) -> str:
    path = write_expected_table(
        pl.DataFrame(
            {"policy": [None], "variable": ["doubled"], "value": [total]},
            schema={"policy": pl.String, "variable": pl.String, "value": pl.Float64},
        ),
        tmp_path / "totals.parquet",
        id_column="policy_id",
        source_policies=3,
        tool="tests",
        tool_version="1",
        source_digest=None,
        totals_policies=covers,
    )
    return str(path)


def test_totals_over_another_book_exit_2_naming_both_counts(tmp_path: Path) -> None:
    code, book = _files(tmp_path)

    result = runner.invoke(
        app, ["grade", code, book, "--expected", _totals(tmp_path, 1_200.0, covers=5)]
    )

    assert result.exit_code == Status.NO_ANSWER
    said = " ".join(result.stderr.split())
    assert "5 policies" in said
    assert "holds 3" in said


def test_a_table_of_totals_only_exits_0_saying_so(tmp_path: Path) -> None:
    code, book = _files(tmp_path)

    result = runner.invoke(
        app, ["grade", code, book, "--expected", _totals(tmp_path, 1_200.0, covers=3)]
    )

    assert result.exit_code == Status.ANSWERED, result.output
    assert "on book totals only, no policy compared" in _first(result)


def test_a_book_total_out_by_two_percent_exits_1_on_n8(tmp_path: Path) -> None:
    code, book = _files(tmp_path)

    result = runner.invoke(
        app,
        ["grade", code, book, "--expected", _totals(tmp_path, 1_176.0, covers=3)],
    )

    assert result.exit_code == Status.FINDING, result.output
    assert "N8" in result.stdout


def test_json_carries_the_totals_compared(tmp_path: Path) -> None:
    code, book = _files(tmp_path)

    result = runner.invoke(
        app,
        [
            "grade",
            code,
            book,
            "--expected",
            _totals(tmp_path, 1_200.0, covers=3),
            "--json",
        ],
    )

    document = json.loads(result.stdout)
    assert document["themes"]["numbers"]["totals_compared"] == 1
    assert document["policies"]["totals_policies"] == 3


def test_a_table_with_a_gap_says_how_many_positions_it_left_empty(
    tmp_path: Path,
) -> None:
    code, book = _files(tmp_path)
    path = write_expected_table(
        pl.DataFrame(
            {
                "policy": [1, 2, 3],
                "variable": ["doubled"] * 3,
                "value": [[200.0], [None], [600.0]],
                "single": [True] * 3,
            },
            schema={
                "policy": pl.Int64,
                "variable": pl.String,
                "value": pl.List(pl.Float64),
                "single": pl.Boolean,
            },
        ),
        tmp_path / "gapped.parquet",
        id_column="policy_id",
        source_policies=3,
        tool="tests",
        tool_version="1",
        source_digest=None,
    )

    result = runner.invoke(
        app, ["grade", code, book, "--expected", str(path), "--json"]
    )

    assert result.exit_code == Status.ANSWERED, result.output
    assert json.loads(result.stdout)["themes"]["numbers"]["not_stated"] == 1


# --- the idiom theme and --only ------------------------------------------------

_LOOPS = """
    def main(af):
        af.doubled = af.sum_assured * 2.0
        for _ in range(3):
            last = af.doubled.projection.previous_period(fill_value=0.0)
            af.doubled = last * 0.0 + af.doubled
        return af
"""


def test_the_idiom_line_counts_its_findings_beside_a_yes(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        [
            "grade",
            *_files(tmp_path, _LOOPS),
            "--expected",
            _expected(tmp_path, [200.0, 400.0, 600.0]),
        ],
    )

    assert result.exit_code == Status.ANSWERED, result.output
    assert _first(result).endswith("· 1 idiom finding")
    idiom = next(
        line for line in result.stdout.splitlines() if line.startswith("idiom")
    )
    assert "1 finding" in idiom
    assert "I2" in result.stdout
    assert "model.py:4" in result.stdout


def test_json_carries_the_idiom_theme_and_its_findings(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        [
            "grade",
            *_files(tmp_path, _LOOPS),
            "--expected",
            _expected(tmp_path, [200.0, 400.0, 600.0]),
            "--json",
        ],
    )

    document = json.loads(result.stdout)
    assert document["themes"]["idiom"] == {"status": "reported", "findings": 1}
    (finding,) = [f for f in document["findings"] if f["theme"] == "idiom"]
    assert (finding["code"], finding["where"], finding["decides"]) == (
        "I2",
        "model.py:4",
        False,
    )


def test_only_idiom_answers_without_running_the_model(tmp_path: Path) -> None:
    # A model that raises still answers: --only idiom reads the source and
    # never runs the book.
    code, book = _files(tmp_path, _RAISES)

    result = runner.invoke(app, ["grade", code, book, "--only", "idiom", "--json"])

    document = json.loads(result.stdout)
    assert result.exit_code == Status.UNDECIDED, result.output
    assert document["answer"] == "not_shown"
    assert document["themes"]["idiom"]["status"] == "reported"
    assert document["themes"]["numbers"] == {
        "status": "not_checked",
        "reason": "not asked for",
    }
    assert document["themes"]["speed"]["reason"] == "not asked for"


def test_only_numbers_leaves_idiom_not_asked_for(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        [
            "grade",
            *_files(tmp_path, _LOOPS),
            "--expected",
            _expected(tmp_path, [200.0, 400.0, 600.0]),
            "--only",
            "numbers",
        ],
    )

    assert result.exit_code == Status.ANSWERED, result.output
    idiom = next(
        line for line in result.stdout.splitlines() if line.startswith("idiom")
    )
    assert "not asked for" in idiom
    assert "idiom finding" not in _first(result)


def test_only_given_twice_runs_both(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        [
            "grade",
            *_files(tmp_path, _LOOPS),
            "--expected",
            _expected(tmp_path, [200.0, 400.0, 600.0]),
            "--only",
            "numbers",
            "--only",
            "idiom",
            "--json",
        ],
    )

    document = json.loads(result.stdout)
    assert document["answer"] == "yes"
    assert document["themes"]["idiom"]["findings"] == 1


def test_only_an_unknown_theme_is_refused(tmp_path: Path) -> None:
    result = runner.invoke(app, ["grade", *_files(tmp_path), "--only", "style"])

    assert result.exit_code == Status.NO_ANSWER
    assert "style" in " ".join(result.output.split())


def test_an_idiom_scan_that_cannot_read_the_source_leaves_the_numbers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Idiom never decides the answer, so it never takes it away: a scan that
    # fails says so on its own line and the numbers are graded.
    from gaspatchio.grading import _command

    def failing(_entry: Path) -> object:
        msg = "too deep"
        raise RecursionError(msg)

    monkeypatch.setattr(_command, "scan_the_idiom", failing)

    result = runner.invoke(
        app,
        [
            "grade",
            *_files(tmp_path),
            "--expected",
            _expected(tmp_path, [200.0, 400.0, 600.0]),
            "--json",
        ],
    )

    document = json.loads(result.stdout)
    assert result.exit_code == Status.ANSWERED, result.output
    assert document["answer"] == "yes"
    assert document["themes"]["idiom"]["status"] == "not_checked"
    assert "too deep" in document["themes"]["idiom"]["reason"]


def test_an_entry_that_does_not_parse_says_idiom_not_checked(tmp_path: Path) -> None:
    code, book = _files(tmp_path, "def main(af:\n")

    result = runner.invoke(app, ["grade", code, book, "--only", "idiom", "--json"])

    document = json.loads(result.stdout)
    assert document["themes"]["idiom"]["status"] == "not_checked"
    assert "does not parse" in document["themes"]["idiom"]["reason"]


# --- speed (increment 3) and the projected time (ruled 2026-11-20) -------------


def test_a_graded_run_reports_its_own_speed(tmp_path: Path) -> None:
    code, book = _files(tmp_path)
    expected = _expected(tmp_path, [200.0, 400.0, 600.0])

    as_json = runner.invoke(
        app, ["grade", code, book, "--expected", expected, "--json"]
    )
    as_text = runner.invoke(app, ["grade", code, book, "--expected", expected])

    speed = json.loads(as_json.stdout)["themes"]["speed"]
    assert as_json.exit_code == Status.ANSWERED, as_json.output
    assert speed["status"] == "reported"
    assert speed["policies"] == 3
    assert speed["book_size"] == 3
    assert speed["model_seconds"] > 0
    assert speed["comparison_seconds"] >= 0
    assert speed["batches_seconds"] == pytest.approx(
        speed["model_seconds"] - speed["seeds_seconds"]
    )
    assert speed["peak_mb"] > 0
    assert speed["machine"]["cores"] >= 1
    assert speed["layout"]
    assert speed["projected_seconds"] is None
    assert speed["not_projected"] is None
    lines = as_text.stdout.splitlines()
    (line,) = [one for one in lines if one.startswith("speed")]
    assert "measured" in line
    assert " · peak " in line
    assert "3 policies" in line
    assert any("this machine: " in one and "comparison " in one for one in lines)
    assert not any("projected for" in one for one in lines)


def test_a_book_size_below_the_policies_given_is_refused(tmp_path: Path) -> None:
    code, book = _files(tmp_path)

    result = runner.invoke(app, ["grade", code, book, "--book-size", "2"])

    assert result.exit_code == Status.NO_ANSWER, result.output
    assert "--book-size" in result.output


def test_a_book_size_equal_to_the_policies_given_projects_nothing(
    tmp_path: Path,
) -> None:
    code, book = _files(tmp_path)

    result = runner.invoke(app, ["grade", code, book, "--book-size", "3", "--json"])

    speed = json.loads(result.stdout)["themes"]["speed"]
    assert speed["book_size"] == 3
    assert speed["projected_seconds"] is None
    assert speed["not_projected"] is None


def test_a_larger_book_is_projected_from_the_trial_batches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from gaspatchio.grading import _command
    from gaspatchio.runner import BookProjection

    seen: list[int] = []
    started_up: list[float] = []

    def projected(
        _sizing: object, book_size: int, *, startup_seconds: float
    ) -> BookProjection:
        seen.append(book_size)
        started_up.append(startup_seconds)
        return BookProjection(
            420.0,
            None,
            fixed_seconds=2.0,
            seconds_per_policy=0.004,
            batch=5_000,
            seeds_seconds=6.0,
            startup_seconds=2.5,
        )

    monkeypatch.setattr(_command, "project_book_seconds", projected)
    code, book = _files(tmp_path)

    as_text = runner.invoke(app, ["grade", code, book, "--book-size", "100000"])
    as_json = runner.invoke(
        app, ["grade", code, book, "--book-size", "100000", "--json"]
    )

    assert seen == [100_000, 100_000]
    # Ruled 2026-11-22: the process's start-up before the run's first trial batch.
    assert all(seconds > 0.0 for seconds in started_up)
    assert (
        "projected for gspio run -o of 100,000 policies: about 7 minutes, "
        "from the trial batches" in as_text.stdout
    )
    speed = json.loads(as_json.stdout)["themes"]["speed"]
    assert speed["book_size"] == 100_000
    assert speed["projected_seconds"] == 420.0
    assert speed["projection"] == {
        "of": "gspio run -o",
        "from": "trial batches",
        "fixed_seconds": 2.0,
        "seconds_per_policy": 0.004,
        "batch": 5_000,
        "seeds_seconds": 6.0,
        "startup_seconds": 2.5,
    }


def test_a_larger_book_is_seeded_for_as_that_book_would_be(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Ruled 2026-11-22: the grade's trial batches are those run -o would run on the
    # --book-size book, so the line is not drawn through the warm-up pair.
    from gaspatchio.grading import _command

    asked: list[int | None] = []
    real = _command.run_model_in_batches

    def recording(*args: object, **kwargs: object) -> object:
        asked.append(kwargs.get("seed_for"))  # type: ignore[arg-type]
        return real(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(_command, "run_model_in_batches", recording)
    code, book = _files(tmp_path)

    runner.invoke(app, ["grade", code, book, "--book-size", "100000"])
    runner.invoke(app, ["grade", code, book])

    assert asked == [100_000, None]


def test_a_book_too_small_for_trial_batches_says_why_it_is_not_projected(
    tmp_path: Path,
) -> None:
    code, book = _files(tmp_path)

    as_text = runner.invoke(app, ["grade", code, book, "--book-size", "100000"])
    as_json = runner.invoke(
        app, ["grade", code, book, "--book-size", "100000", "--json"]
    )

    assert (
        "time not projected: too few policies given for trial batches" in as_text.stdout
    )
    speed = json.loads(as_json.stdout)["themes"]["speed"]
    assert speed["projected_seconds"] is None
    assert speed["not_projected"] == "too few policies given for trial batches"
    # Ruled 2026-11-22: start-up is measured whether or not the time is projected.
    assert speed["startup_seconds"] > 0.0


def test_only_speed_runs_the_book_and_leaves_the_numbers(tmp_path: Path) -> None:
    code, book = _files(tmp_path)

    result = runner.invoke(
        app,
        [
            "grade",
            code,
            book,
            "--expected",
            _expected(tmp_path, [200.0, 400.0, 600.0]),
            "--only",
            "speed",
            "--json",
        ],
    )

    document = json.loads(result.stdout)
    assert result.exit_code == Status.UNDECIDED, result.output
    assert document["themes"]["numbers"]["reason"] == "not asked for"
    assert document["themes"]["idiom"]["reason"] == "not asked for"
    assert document["themes"]["speed"]["status"] == "reported"


def test_a_model_that_did_not_run_has_no_speed(tmp_path: Path) -> None:
    code, book = _files(tmp_path, "def main(af):\n    raise ValueError('no')\n")

    result = runner.invoke(app, ["grade", code, book, "--json"])

    speed = json.loads(result.stdout)["themes"]["speed"]
    assert speed["status"] == "not_checked"
    assert speed["reason"].startswith("the model did not run: ")


def test_only_speed_on_a_model_that_raises_says_why(tmp_path: Path) -> None:
    code, book = _files(tmp_path, "def main(af):\n    raise ValueError('no rates')\n")

    result = runner.invoke(app, ["grade", code, book, "--only", "speed", "--json"])

    speed = json.loads(result.stdout)["themes"]["speed"]
    assert speed["status"] == "not_checked"
    assert speed["reason"].startswith("the model did not run: ")
    assert "no rates" in speed["reason"]


def test_a_model_that_runs_as_one_batch_has_no_batches_to_price() -> None:
    from gaspatchio import runner as runner_module
    from gaspatchio.grading import _command
    from gaspatchio.runner import ModelRunResult, RunSizing

    seeds = tuple(
        runner_module._Seed(  # noqa: SLF001 -- the sizer's own record
            policies=n, peak_bytes=2**20 * n, result_bytes=n, seconds=1.0 + n / 100
        )
        for n in (25, 100, 1_000)
    )
    ran = ModelRunResult(
        route="model.py:3 reads across rows, so the 5,000-policy book ran as one batch",
        sizing=RunSizing(seeds_seconds=12.0, budget_bytes=2**33, seeds=seeds),
    )

    speed = _command._the_speed(  # noqa: SLF001 -- the speed line's assembly
        ran,
        model_seconds=30.0,
        comparison_seconds=1.0,
        policies=5_000,
        book_size=100_000,
        before_the_run=1.5,
    )

    assert speed.projection is not None
    assert speed.projection.seconds is None
    assert speed.projection.not_projected == (
        "the model runs as one batch, so the book has no batches to price"
    )
    # Ruled 2026-11-22: the start-up it measured, though there is nothing to add it to.
    assert speed.startup_seconds == 1.5


def test_a_model_that_runs_as_one_batch_projects_no_memory_for_the_book() -> None:
    from gaspatchio.grading import _command
    from gaspatchio.runner import ModelRunResult

    ran = ModelRunResult(
        route="model.py:3 reads across rows, so the 5,000-policy book ran as one batch"
    )

    speed = _command._the_speed(  # noqa: SLF001 -- the speed line's assembly
        ran,
        model_seconds=30.0,
        comparison_seconds=1.0,
        policies=5_000,
        book_size=100_000,
    )

    assert speed.memory_not_projected == (
        "memory for the book not projected: the model runs as one batch"
    )


def test_policies_that_fit_one_batch_cannot_say_whether_the_book_is_cut(
    tmp_path: Path,
) -> None:
    code, book = _files(tmp_path)

    as_text = runner.invoke(app, ["grade", code, book, "--book-size", "100000"])
    as_json = runner.invoke(
        app, ["grade", code, book, "--book-size", "100000", "--json"]
    )
    alone = runner.invoke(app, ["grade", code, book, "--json"])

    said = "not known whether the book runs in batches: too few policies given"
    assert said in as_text.stdout
    assert json.loads(as_json.stdout)["themes"]["speed"]["memory_not_projected"] == said
    assert json.loads(alone.stdout)["themes"]["speed"]["memory_not_projected"] is None


def test_an_uncut_book_s_projected_time_carries_the_caveat() -> None:
    # Ruled 2026-11-22: where the grade ran its policies whole and a time is projected,
    # the line says the time assumes the book runs in batches.
    from gaspatchio import runner as runner_module
    from gaspatchio.grading import _command
    from gaspatchio.runner import ModelRunResult, RunSizing

    seeds = tuple(
        runner_module._Seed(  # noqa: SLF001 -- the sizer's own record
            policies=n, peak_bytes=2**20 * n, result_bytes=n, seconds=1.0 + n / 100
        )
        for n in (25, 100, 1_000)
    )
    ran = ModelRunResult(
        sizing=RunSizing(seeds_seconds=12.0, budget_bytes=2**33, seeds=seeds)
    )

    speed = _command._the_speed(  # noqa: SLF001 -- the speed line's assembly
        ran,
        model_seconds=30.0,
        comparison_seconds=1.0,
        policies=5_000,
        book_size=100_000,
    )

    assert speed.projection is not None
    assert speed.projection.seconds is not None
    assert speed.memory_not_projected == (
        "not known whether the book runs in batches: too few policies given; "
        "the time projected assumes it does"
    )
