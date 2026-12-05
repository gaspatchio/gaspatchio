# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""``gspio grade``: can this model be relied on in place of the one it came from.

Registered beside ``run`` in :mod:`gaspatchio.cli`. It runs the model once
over the policy data, by the route ``gspio run -o`` takes -- in batches
sized to the machine, ``GASPATCHIO_MEMORY_LIMIT`` honoured -- compares each
batch to the table's rows for its policies, and answers on its first line.
"""

from __future__ import annotations

import time
from dataclasses import replace
from pathlib import Path
from typing import Annotated, Final, NoReturn

import polars as pl
import psutil
import typer
from rich.console import Console
from rich.markup import escape

from gaspatchio._cli_contract import (
    JsonOutput,
    Status,
    answer,
    answering,
    exits,
    refuse_an_output_with_no_place,
    refuse_one_file_named_twice,
    report_output_option,
    store_report,
)
from gaspatchio._dtypes import with_integers_as_i64
from gaspatchio.runner import (
    BookProjection,
    ModelRunConfig,
    ModelRunResult,
    project_book_seconds,
    run_model_in_batches,
)
from gaspatchio.scenarios._memory import IrreducibleCellError
from gaspatchio.util import read_model_points

from . import _audit, _identity
from ._audit import audit_the_model
from ._delivery import Grading, OutputRefused
from ._expected import (
    ExpectedTableRefused,
    read_expected_table,
    refuse_policies_the_book_lacks,
    refuse_totals_over_another_book,
    the_id_column,
)
from ._idiom import IdiomScan, scan_the_idiom
from ._report import (
    THEMES,
    GradeReport,
    breadth_of,
    grade_report,
    numbers_not_asked,
    with_audit,
    with_idiom,
    with_model,
    with_speed,
)
from ._speed import SpeedFacts, peak_bytes, this_machine

__all__ = ["GRADE_EPILOG", "GRADE_HELP", "grade"]

GRADE_HELP: Final = (
    "Answer whether a model can be relied on in place of the one it came from.\n\n"
    "Runs the model once over its policy data and compares its output, a batch at "
    "a time, to a table of the values the source model gives -- one row a value: "
    "policy, variable, period from 0, value, and an empty policy for a total over "
    "the whole book -- written with "
    "gaspatchio.grading.write_expected_table. The first line says YES, NO or NOT "
    "SHOWN, on how many of the source's policies, with the idiom findings counted "
    "beside it. With --audit it also runs the four audit checks, and a check that "
    "fails or cannot be made turns the answer to NO. A preview."
)
GRADE_EPILOG: Final = exits(Status.FINDING, Status.UNDECIDED)

_err = Console(stderr=True)


def grade(  # noqa: PLR0913, PLR0917 -- a command's arguments and options
    code_path: Annotated[
        Path,
        typer.Argument(
            help="Path to the model code file",
            exists=True,
            file_okay=True,
            dir_okay=False,
            readable=True,
            resolve_path=True,
        ),
    ],
    model_points_path: Annotated[
        Path,
        typer.Argument(
            help="Path to the policy data (.parquet or .csv), as gspio run takes it",
            exists=True,
            file_okay=True,
            dir_okay=False,
            readable=True,
            resolve_path=True,
        ),
    ],
    expected: Annotated[
        Path | None,
        typer.Option(
            "--expected",
            exists=True,
            file_okay=True,
            dir_okay=False,
            readable=True,
            resolve_path=True,
            help=(
                "The table of expected values (.parquet or .csv). Without it the "
                "numbers are not compared, and the answer is NOT SHOWN"
            ),
            metavar="EXPECTED",
        ),
    ] = None,
    policy_id_column: Annotated[
        str | None,
        typer.Option(
            "--policy-id-column",
            help=(
                "The policy data's column the expected table's policy names its "
                "policies by. A csv table has no place to record it; a table "
                "written by write_expected_table records it, and this must agree"
            ),
            metavar="COLUMN",
        ),
    ] = None,
    only: Annotated[
        list[str] | None,
        typer.Option(
            "--only",
            help=(
                "Run this theme alone -- numbers, idiom, speed or audit; given more "
                "than once, those themes. --only idiom reads the model's source and "
                "does not run the book"
            ),
            metavar="THEME",
        ),
    ] = None,
    book_size: Annotated[
        int | None,
        typer.Option(
            "--book-size",
            min=1,
            help=(
                "The policies in the whole book, where the policy data given is a "
                "sample of it: the speed line projects the book's time from the "
                "run's trial batches. Default: the policies given"
            ),
            metavar="N",
        ),
    ] = None,
    audit: Annotated[  # noqa: FBT002 -- a CLI flag
        bool,
        typer.Option(
            "--audit",
            help=(
                "Run the four audit checks: the record is sealed, it names these "
                "files, every number has a source, and a second run gives the same "
                "record. One that fails or cannot be made turns the answer to NO"
            ),
        ),
    ] = False,
    assumptions: Annotated[
        list[Path] | None,
        typer.Option(
            "--assumptions",
            exists=True,
            file_okay=False,
            dir_okay=True,
            resolve_path=True,
            help=(
                "A further folder the audit checks look for assumption tables in, "
                "beside the model's own folder and the working folder"
            ),
            metavar="DIR",
        ),
    ] = None,
    json_output: JsonOutput = False,  # noqa: FBT002 -- a CLI flag
    output_file: Annotated[Path | None, report_output_option()] = None,
) -> None:
    """Grade a model against the values its source gives.

    [bold green]Example:[/bold green]
        gspio grade model.py policies.parquet --expected expected.parquet
        gspio grade model.py policies.parquet --expected expected.parquet --json
        gspio grade model.py policies.parquet --only idiom
        gspio grade model.py sample.parquet --book-size 100000
        gspio grade model.py policies.parquet --expected expected.parquet --audit
    """
    with answering(json_output=json_output, consoles=(_err,)):
        _grade(
            code_path,
            model_points_path,
            expected,
            output_file,
            json_output,
            _the_themes_asked(only, audit=audit),
            book_size,
            tuple(assumptions or ()),
            policy_id_column,
        )


def _grade(  # noqa: PLR0913, PLR0917 -- the command's inputs, passed through
    code_path: Path,
    model_points_path: Path,
    expected: Path | None,
    output_file: Path | None,
    json_output: bool,  # noqa: FBT001 -- passed through from the flag
    asked: frozenset[str],
    book_size: int | None,
    assumptions: tuple[Path, ...] = (),
    policy_id_column: str | None = None,
) -> None:
    """Grade, inside the one JSON document --json answers with."""
    # The process's own time before the grade's work: the interpreter and
    # the imports, as run -o's wall time includes them (ruled 2026-11-22).
    before_the_command = _since_the_process_began()
    refuse_an_output_with_no_place(output_file)
    refuse_one_file_named_twice(
        [("--output", output_file)],
        [
            ("CODE_PATH", code_path),
            ("POLICY_DATA", model_points_path),
            ("--expected", expected),
        ],
    )
    if assumptions and "audit" not in asked:
        _refuse(
            "--assumptions says where the audit checks look for tables, and the "
            "audit is not asked for: add --audit, or drop --assumptions."
        )
    idiom, unscanned = _the_idiom(code_path) if "idiom" in asked else (None, None)
    if not asked & {"numbers", "speed"}:
        # The themes asked for need no run: the book is not read or run. The
        # audit, where asked, makes its own two runs.
        report = with_idiom(numbers_not_asked(None), idiom, asked, failure=unscanned)
        refused = (
            _refused_without_a_run(code_path, model_points_path)
            if "audit" in asked
            else None
        )
        report = _the_audit(
            with_model(
                report,
                _identity.without_a_run(
                    code_path,
                    "the grade did not run the model: --only "
                    + ", ".join(one for one in THEMES if one in asked),
                ),
            ),
            code_path,
            model_points_path,
            asked,
            assumptions,
            refused=refused,
        )
        _say(_the_audit_s_identities(report), output_file, json_output)
        return
    try:
        book = with_integers_as_i64(read_model_points(model_points_path).collect())
    except Exception as unread:  # noqa: BLE001 -- any reader's refusal is the same answer
        _refuse(
            f"The policy data {model_points_path.name!r} could not be read: {unread}"
        )
    if book_size is not None and book_size < book.height:
        _refuse(
            f"--book-size {book_size:,} is fewer policies than the "
            f"{book.height:,} the policy data gives: the book is at least the "
            "policies graded."
        )
    try:
        comparing = expected is not None and "numbers" in asked
        table = read_expected_table(expected) if comparing and expected else None
        id_column = (
            None
            if table is None
            else the_id_column(book, table, named=policy_id_column)
        )
        if table is not None and id_column is not None:
            refuse_policies_the_book_lacks(book, id_column, table)
            refuse_totals_over_another_book(book.height, table)
    except ExpectedTableRefused as refused:
        _refuse(str(refused))
    grading = Grading(
        table,
        id_column,
        book_ids=None
        if id_column is None
        else frozenset(book[id_column].cast(pl.String).to_list()),
    )
    config = ModelRunConfig(
        directory=code_path.parent,
        model_file=code_path.name,
        model_points_file=str(model_points_path),
        mode="optimize",
        id_column_name=id_column,
    )
    started = time.perf_counter()
    failure, ran = _the_run_s_failure(
        config,
        grading,
        seed_for=book_size
        if book_size is not None and book_size > book.height
        else None,
    )
    run_seconds = time.perf_counter() - started
    in_the_run = grading.comparison_seconds
    totals = grading.result() if table is not None and failure is None else None
    speed = (
        None
        if failure is not None or ran is None
        else _the_speed(
            ran,
            model_seconds=run_seconds - in_the_run,
            comparison_seconds=grading.comparison_seconds,
            policies=book.height,
            book_size=book_size or book.height,
            before_the_run=before_the_command,
        )
    )
    # Taken after the speed facts, so the export they are read off is no
    # part of the run's time or peak; the grade's own run is their subject.
    identities = (
        _identity.without_a_run(code_path, f"the model did not run: {failure}")
        if failure is not None or ran is None
        else _identity.of_the_run(code_path, ran.frame, book)
    )
    report = grade_report(
        totals,
        expected_given=table is not None,
        source_policies=None if table is None else table.source_policies,
        source_tool=None if table is None else table.tool,
        totals_policies=None if table is None else table.totals_policies,
        not_stated=0 if table is None else table.not_stated,
        policies_in_data=book.height,
        model_failure=failure,
        breadth=breadth_of(
            book, id_column, frozenset() if totals is None else totals.compared_ids
        ),
    )
    if "numbers" not in asked:
        report = numbers_not_asked(book.height)
    report = with_speed(
        report,
        speed if "speed" in asked else None,
        unread=None
        if "speed" not in asked or speed is not None
        else "the model did not run" + ("" if failure is None else f": {failure}"),
    )
    report = with_idiom(report, idiom, asked, failure=unscanned)
    report = with_model(report, identities)
    # The audit runs after the speed facts are taken, so the peak and the
    # times on the speed line stay the grade's own run's.
    _say(
        _the_audit(
            report,
            code_path,
            model_points_path,
            asked,
            assumptions,
            failure=failure,
            refused=None
            if ran is None or "audit" not in asked
            else _audit.too_large(
                _audit.projected_export_bytes(
                    _audit.the_run_s_cost(ran.sizing),
                    run_peak=None if speed is None else speed.peak_bytes,
                    policies=book.height,
                ),
                # Ruled 2026-11-24: the budget the run was held to, read before it ran.
                # Read now, the process still holds the run's memory.
                _audit.audit_budget_bytes()
                if ran.sizing is None
                else ran.sizing.budget_bytes,
                book.height,
            ),
        ),
        output_file,
        json_output,
    )


def _the_audit_s_identities(report: GradeReport) -> GradeReport:
    """Return ``report`` naming the model by its audit file, where it ran none itself.

    A grade that ran no model of its own has only the model file's digest;
    where its audit theme exported the model, the audit file names all four,
    and those are the strings a reviewer compares. Where the export did not
    run, the report keeps saying why it has none.
    """
    facts = report.audit
    if facts is not None and facts.model is not None:
        return with_model(report, facts.model)
    if facts is not None and facts.reason is not None:
        return with_model(
            report,
            replace(
                report.model,
                not_recorded=f"{report.model.not_recorded}; {facts.reason}",
            ),
        )
    return report


def _refused_without_a_run(code_path: Path, model_points_path: Path) -> str | None:
    """Return why ``--only audit`` will not export this book, or None where it fits.

    No run is made, so the export's peak is projected from the sizer's trial
    batches alone (ruled 2026-11-24). Policy data that cannot be read is left to the
    export to say so.
    """
    try:
        policies = read_model_points(model_points_path).collect().height
    except Exception:  # noqa: BLE001 -- the export says why it cannot read it
        return None
    cost, budget = _audit.trial_cost(code_path, model_points_path)
    return _audit.too_large(
        _audit.projected_export_bytes(cost, run_peak=None, policies=policies),
        _audit.audit_budget_bytes() if budget is None else budget,
        policies,
    )


def _the_audit(  # noqa: PLR0913 -- the report and what the audit runs on
    report: GradeReport,
    code_path: Path,
    model_points_path: Path,
    asked: frozenset[str],
    assumptions: tuple[Path, ...],
    *,
    failure: str | None = None,
    refused: str | None = None,
) -> GradeReport:
    """Return ``report`` with the audit theme, where it was asked for.

    The tables are looked for in the model's own folder, the working folder
    and each ``--assumptions`` folder, in that order. A model that did not
    run in the grade is not exported again: the audit could not be checked.
    """
    if "audit" not in asked:
        return report
    if failure is not None:
        return with_audit(report, None, unread=f"the model did not run: {failure}")
    if refused is not None:
        # Ruled 2026-11-24: a book its export cannot hold is refused with the reason,
        # rather than run and killed with no first line.
        return with_audit(report, None, unread=refused)
    folders = tuple(dict.fromkeys((code_path.parent, Path.cwd(), *assumptions)))
    return with_audit(
        report,
        audit_the_model(
            code_path, model_points_path, folders=folders, idiom=report.idiom
        ),
    )


# A line through two peaks of a model that runs as one batch missed the book's
# memory both ways -- 0.43 and 1.18 of it on a made-up model
# (2026-11-20) -- so it is not drawn, and the line says so.
_ONE_BATCH: Final = "memory for the book not projected: the model runs as one batch"
_FITS_ONE: Final = "not known whether the book runs in batches: too few policies given"
# Ruled 2026-11-22: a book the grade never cut may read across rows; where a time is
# projected for it anyway, the line says the time assumes the cut.
_FITS_ONE_TIMED: Final = f"{_FITS_ONE}; the time projected assumes it does"


def _the_speed(  # noqa: PLR0913 -- the run's facts, each named
    ran: ModelRunResult,
    *,
    model_seconds: float,
    comparison_seconds: float,
    policies: int,
    book_size: int,
    before_the_run: float = 0.0,
) -> SpeedFacts:
    """Return the grade's own run as the speed line reports it (2026-11-19).

    ``before_the_run`` is the process's time before the command began; the
    book's projected start-up adds the run's own loading to it, before its
    first trial batch.
    """
    # The run's own sentence: how it cut the book, or the read across rows
    # that sent it through whole; a book that fits one batch says so.
    startup = before_the_run + (
        0.0 if ran.sizing is None else ran.sizing.loading_seconds
    )
    if ran.route:
        layout = ran.route
    elif ran.cut:
        layout = ran.cut[:1].lower() + ran.cut[1:].rstrip(".")
    else:
        layout = f"ran the {policies:,}-policy book as one batch"
    projection = (
        None
        if book_size <= policies
        else _the_projection(ran, book_size, startup_seconds=startup)
    )
    return SpeedFacts(
        model_seconds=model_seconds,
        seeds_seconds=0.0 if ran.sizing is None else ran.sizing.seeds_seconds,
        comparison_seconds=comparison_seconds,
        peak_bytes=peak_bytes(),
        policies=policies,
        book_size=book_size,
        layout=layout,
        machine=this_machine(),
        projection=projection,
        memory_not_projected=None
        if book_size <= policies or ran.cut
        else _ONE_BATCH
        if ran.route
        else _FITS_ONE
        if projection is None or projection.seconds is None
        else _FITS_ONE_TIMED,
        startup_seconds=startup,
    )


def _the_projection(
    ran: ModelRunResult, book_size: int, *, startup_seconds: float = 0.0
) -> BookProjection:
    """Project the book's time from the trial batches, where it runs in batches.

    A model that reads across rows ran its policies as one batch and would
    run its book as one: there are no batches to price, and the memory, not
    the time, is what that book is up against.
    """
    if ran.route is not None:
        return BookProjection(
            None, "the model runs as one batch, so the book has no batches to price"
        )
    return project_book_seconds(ran.sizing, book_size, startup_seconds=startup_seconds)


def _since_the_process_began() -> float:
    """Return the seconds since this process began, or 0 where it cannot be read."""
    try:
        began: float = psutil.Process().create_time()
        return max(0.0, time.time() - began)
    except psutil.Error:
        return 0.0


def _the_idiom(code_path: Path) -> tuple[IdiomScan | None, str | None]:
    """Scan the model's source; on a failure, say why and scan nothing.

    Idiom never decides the answer, so it never takes it away: whatever
    goes wrong in reading the source, the numbers are still graded.
    """
    try:
        return scan_the_idiom(code_path), None
    except Exception as raised:  # noqa: BLE001 -- a scan's failure is said, never raised
        return (
            None,
            f"the source could not be scanned: {type(raised).__name__}: {raised}",
        )


def _say(report: GradeReport, output_file: Path | None, json_output: bool) -> None:  # noqa: FBT001 -- the flag
    """Print the report, store it where -o names, and exit with its status."""
    document = report.document()
    store_report(document, output_file)
    if json_output:
        answer(**document)
    else:
        typer.echo(report.text())
    if report.status != Status.ANSWERED:
        raise typer.Exit(report.status)


def _the_themes_asked(only: list[str] | None, *, audit: bool = False) -> frozenset[str]:
    """Return the themes asked: ``--only``'s or all but the audit, with ``--audit``'s.

    The audit runs only when asked (ruled 2026-11-16), by ``--audit`` or
    ``--only audit``. A theme with no such name is refused (2), naming the
    four there are.
    """
    with_the_audit = frozenset({"audit"} if audit else ())
    if not only:
        return frozenset(THEMES) - {"audit"} | with_the_audit
    unknown = sorted(set(only) - set(THEMES))
    if unknown:
        _refuse(
            f"--only takes a theme -- {', '.join(THEMES)} -- and was given "
            f"{', '.join(repr(one) for one in unknown)}."
        )
    return frozenset(only) | with_the_audit


def _the_run_s_failure(
    config: ModelRunConfig, grading: Grading, *, seed_for: int | None = None
) -> tuple[str | None, ModelRunResult | None]:
    """Run the model, handing ``grading`` its batches; return the run and any failure.

    A model that cannot be loaded, that raises, or one policy of which is
    more than the machine can hold, did not run: that is a result about the
    model, said on the first line. An output the table cannot be matched to
    is refused (2).
    """
    try:
        ran = run_model_in_batches(
            config, batch_size="auto", deliver=grading, seed_for=seed_for
        )
    except OutputRefused as refused:
        _refuse(str(refused))
    except IrreducibleCellError as too_large:
        return str(too_large).strip().splitlines()[0], None
    except Exception as raised:  # noqa: BLE001 -- a model that cannot be loaded did not run
        return f"{type(raised).__name__}: {raised}".strip().splitlines()[0], None
    if ran.status == "error":
        return (ran.error_message or "the model raised").strip().splitlines()[0], ran
    return None, ran


def _refuse(why: str) -> NoReturn:
    """Say ``why`` on stderr and exit with no answer (2)."""
    _err.print(f"[red]{escape(why)}[/red]")
    raise typer.Exit(Status.NO_ANSWER)
