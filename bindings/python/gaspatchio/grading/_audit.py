# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The audit theme: the four checks, run in process (increment 5).

Ruled (2026-11-16): a sealed record exists and has not been altered; the
model, the policy data, the assumption tables and the results are the ones
the record names; every number has a source; a second run gives the same
record. The grade holds no copy of any of them. It exports the model's audit
file as ``gspio audit export --profile executable --results`` writes it, and
reads the checks off ``validate_artifact``, ``verify_artifact`` and
``diff_artifacts``, the functions the ``audit`` commands call.
"""

from __future__ import annotations

import json
import re
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Literal

from gaspatchio._dtypes import with_integers_as_i64
from gaspatchio.frame import run_model as frame_run_model
from gaspatchio.frame.base import _frame_over_the_book
from gaspatchio.frame.graph import GraphExportConfig, GraphExporter, ModelIdentity
from gaspatchio.frame.graph._model_files import book_from_file
from gaspatchio.frame.graph.diff import diff_artifacts
from gaspatchio.frame.graph.policies import select_policies
from gaspatchio.frame.graph.row_identity import (
    pin_each_entry,
    stamp_the_book,
    without_the_stamp,
)
from gaspatchio.frame.graph.validate import (
    _A_LEAF_HAS_NONE,
    _AN_INJECTION_HAS_NONE,
    _HANDED_OVER,
    validate_artifact,
)
from gaspatchio.frame.graph.verify import verify_artifact
from gaspatchio.grading._identity import of_the_audit_file
from gaspatchio.grading._speed import peak_bytes
from gaspatchio.runner import (
    ModelRunConfig,
    _auto_sizing,
    _resolve_id_column,
    _the_cost_of_a_batch,
    load_model_from_path,
)
from gaspatchio.scenarios import _auto_batch, _memory
from gaspatchio.util import read_model_points

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Sequence

    from gaspatchio.frame.graph import Check, ValidationReport, VerificationReport
    from gaspatchio.frame.graph.diff import DataChange, DiffReport
    from gaspatchio.grading._report import Finding, ModelIdentities
    from gaspatchio.runner import RunSizing, _BatchCost

CheckName = Literal["sealed", "files", "sources", "repeat"]
Outcome = Literal["passed", "failed", "not_checked"]

# The four checks in the order the design rules them (2026-11-16).
CHECKS: Final[tuple[CheckName, ...]] = ("sealed", "files", "sources", "repeat")

# The verify lines check 2 requires to agree. ``model_points`` is read where
# verify reports it; ``git``, ``scenarios``, ``versions`` and
# ``results_manifest`` are none of the four checks, and the 2026-11-16
# measurement the design's 153 of 154 rests on passed them unasked.
_FILES: Final[tuple[str, ...]] = ("results", "book", "source_sha", "modules")
_SOURCES: Final[tuple[str, ...]] = ("holes", "graph")
# Anchored at its end, so a table's name may hold any character, "]" too.
# Ruled 2026-11-24: the audit's export runs the whole book in debug mode,
# in one pass, and is not held to the budget the grade's run keeps to; a
# book whose export is projected over the budget is refused, with its
# reason, rather than run and killed with no first line. ruled 2026-11-24
# set the factor: 3.5 refused three one-policy books whose audit fit with
# 5-6 GB to spare; 2.0 is low by at most 1.5 times
# on every point measured, and the budget is half the memory free, so a
# projection low by less than 2 times cannot get the process killed.
EXPORT_FACTOR: Final = 2.0
_GB: Final = 2**30

_TABLE_LINE: Final = re.compile(r"assumptions\[name=(?P<name>.+)\]\.fingerprint$")


@dataclass(frozen=True, slots=True)
class AuditCheck:
    """One of the four audit checks, and what came of it.

    Attributes:
        number: The check's number, 1 to 4.
        name: ``sealed``, ``files``, ``sources`` or ``repeat``.
        outcome: ``passed``, ``failed`` or ``not_checked``.
        detail: What was found and what to do. Where it passed, what the pass
            rests on (the tables held to their files, the columns of values
            handed over), or None.
        where: The node, file, table or line it names; None where it passed.
        because: The check this one waits on, where it could not be made only
            because that one could not: the first line names the cause.

    """

    number: int
    name: CheckName
    outcome: Outcome
    detail: str | None = None
    where: str | None = None
    because: int | None = None


@dataclass(frozen=True, slots=True)
class AuditFacts:
    """The four checks as the grade ran them, and what they cost.

    Attributes:
        checks: The four checks, in order.
        seconds: The audit's own wall time.
        peak_bytes: The process's peak memory when the audit had run.
        reason: Why none of the checks could be made, where none could.
        model: The identities the first export's audit file states, where it
            was written; a grade that ran no model of its own reports these.

    """

    checks: tuple[AuditCheck, ...]
    seconds: float
    peak_bytes: int | None
    reason: str | None = None
    model: ModelIdentities | None = None


def export_the_run(
    code_path: Path, policy_data: Path, *, results: Path, output: Path
) -> dict[str, object]:
    """Run the model once and write its audit file and results; return the file.

    The route is ``gspio audit export``'s with no ``--policies``, fold,
    filter or scenario plan: the book is read by the reader ``gspio run``
    and ``gspio audit verify`` share, the model runs over all of it in debug
    mode as one collect, and the export is the ``executable`` profile with
    every table's payload, so the deep check recomputes every node and
    table it can rather than reading their digests.

    Args:
        code_path: The model's entry file.
        policy_data: The policies, as ``gspio run`` takes them.
        results: Where the results are written, with their manifest.
        output: Where the audit file is written.

    Returns:
        The audit file, parsed.

    Raises:
        Exception: Whatever the model raises; the caller says it.

    """
    # The function ``audit export`` writes its results with. It lives in
    # cli.py, which imports this package at module level, so it is imported
    # here; moving it out of cli.py is not this increment's work.
    from gaspatchio.cli import _save_results  # noqa: PLC0415

    book = book_from_file(policy_data)
    model = load_model_from_path(code_path, "main")
    # A book that names no policy can still be walked by row position, as
    # ``audit export`` walks it.
    named: str | None
    try:
        id_column = _resolve_id_column(book.columns, None)
        named = id_column
    except ValueError:
        id_column, named = "Policy number", None
    stamped = stamp_the_book(book)
    selection = pin_each_entry(
        select_policies([], book=stamped, id_column=named, source=policy_data.name),
        stamped,
    )
    frame = frame_run_model(
        model, _frame_over_the_book(stamped, mode="debug", retain_superseded=True)
    )
    values = frame.collect()
    exporter = _save_results(
        without_the_stamp(values), results, frame, book=book.columns
    ) or GraphExporter(frame, data_columns=book.columns)
    config = GraphExportConfig(
        model=ModelIdentity.of(code_path, model_points=policy_data, results=results),
        policy_id=selection[0].policy_id,
        policies=selection,
        folds=(),
        policy_id_column=id_column,
        period=None,
        filter_expr=None,
        include_traces=True,
    )
    text = exporter.export(values, config, profile="executable", include_tables="all")
    output.write_text(text)
    document: dict[str, object] = json.loads(text)
    return document


def _check(
    name: CheckName,
    outcome: Outcome,
    detail: str | None = None,
    where: str | None = None,
    because: int | None = None,
) -> AuditCheck:
    """Return one check, numbered as the design numbers it."""
    return AuditCheck(CHECKS.index(name) + 1, name, outcome, detail, where, because)


def _worst(name: CheckName, found: list[AuditCheck]) -> AuditCheck:
    """Return the check's outcome from what each line came to: a failure first."""
    # A line that waits on another check comes after every line that does not.
    ordered = sorted(found, key=lambda one: one.because is not None)
    for outcome in ("failed", "not_checked"):
        those = [one for one in ordered if one.outcome == outcome]
        if those:
            more = f" ({len(those) - 1} more)" if len(those) > 1 else ""
            first = those[0]
            return _check(
                name, first.outcome, f"{first.detail}{more}", first.where, first.because
            )
    return _check(name, "passed")


def check_sealed(
    report: ValidationReport,
    shallow: ValidationReport,
    *,
    handed_over: int = 0,
    graph_agrees: bool = False,
) -> AuditCheck:
    """Return check 1 from the deep validation of the grade's own export.

    An error fails it. A warning the deep check itself raises -- one that is
    not in ``shallow``, the same document read without ``--deep`` -- means
    part of the check was read rather than recomputed, so the check could not
    be made. Two kinds are set aside: a warning every reading gives, such as
    a compilation carrying no movement amounts, is about the document's
    enrichment and not its seal; and the leaf remark every model carries --
    a leaf's identity is its name and its type, with no tree to recompute.

    A column of values handed over at a line -- a column a trip outside the
    frame changed or added, or a Series assigned -- has no tree either: its
    identity is a stamp over its values, which the file does not carry. The
    model run again takes that stamp again, so the remark is set aside where
    verify's ``graph`` line agrees, and the pass says how many there are.
    Where it does not agree, this check waits on check 3.

    Args:
        report: The deep validation.
        shallow: The same document validated without ``deep``.
        handed_over: How many columns of values the document records as
            handed over at a line.
        graph_agrees: Whether the model run again rebuilds the recorded graph.

    """
    everywhere = {(one.where, one.message) for one in shallow.findings}
    found = [
        _check("sealed", "failed", finding.message, finding.where)
        for finding in report.findings
        if finding.severity == "error"
    ] + [
        _check("sealed", "not_checked", finding.message, finding.where)
        for finding in report.findings
        if finding.severity == "warning"
        and (finding.where, finding.message) not in everywhere
        and _A_LEAF_HAS_NONE[0] not in finding.message
        and not (handed_over and _AN_INJECTION_HAS_NONE[0] in finding.message)
    ]
    if handed_over and not graph_agrees:
        found.append(
            _check(
                "sealed",
                "not_checked",
                f"{_counted_columns(handed_over)} handed over at a line, and the "
                "model run again does not rebuild the recorded graph (check 3), so "
                "nothing ties the values to the record.",
                because=CHECKS.index("sources") + 1,
            )
        )
    worst = _worst("sealed", found)
    if worst.outcome != "passed" or not handed_over:
        return worst
    return _check(
        "sealed",
        "passed",
        f"{_counted_columns(handed_over)} handed over at a line, tied by the "
        "graph rebuild",
    )


def _counted_columns(count: int) -> str:
    """Return "1 column of values" or "N columns of values"."""
    return "1 column of values" if count == 1 else f"{count} columns of values"


def _handed_over_in(document: dict[str, object]) -> int:
    """Return how many columns of values the document says were handed over."""
    nodes = document.get("nodes")
    return sum(
        isinstance(node, dict) and node.get("provenance") in _HANDED_OVER
        for node in (nodes if isinstance(nodes, list) else ())
    )


def _the_graph_agrees(report: VerificationReport) -> bool:
    """Return whether the model run again rebuilt the recorded graph."""
    return any(one.name == "graph" and one.outcome == "agree" for one in report.checks)


def _line(check: Check, name: CheckName, where: str) -> AuditCheck:
    """Return what one verify line comes to: agree passes, disagree fails."""
    if check.outcome == "agree":
        return _check(name, "passed")
    outcome: Outcome = "failed" if check.outcome == "disagree" else "not_checked"
    return _check(name, outcome, check.detail, where)


def _lines(
    report: VerificationReport, names: Sequence[str], name: CheckName
) -> list[AuditCheck]:
    """Return what each named verify line came to; a missing line is not checked."""
    by_name = {check.name: check for check in report.checks}
    return [
        _line(by_name[line], name, line)
        if line in by_name
        else _check(name, "not_checked", f"audit verify gave no {line} line", line)
        for line in names
    ]


def _held_to_a_file(entry: object) -> bool:
    """Return whether the record names a file the table is a plain read of."""
    return (
        isinstance(entry, dict)
        and entry.get("kind") == "table"
        and isinstance(entry.get("source_file"), str)
        and not entry.get("shaped_by")
    )


def check_files(report: VerificationReport, document: dict[str, object]) -> AuditCheck:
    """Return check 2: the files are the ones the record names.

    A table the model handed by path is held to its file. A table handed as
    a frame, a reshaped table and a join name no file: their content is in
    the graph's fingerprint, so they pass where verify's ``graph`` line
    agrees -- the model run again now rebuilds the recorded fingerprint.
    """
    found = _lines(report, _FILES, "files")
    by_name = {check.name: check for check in report.checks}
    graph_agrees = _the_graph_agrees(report)
    if "model_points" in by_name and by_name["model_points"].outcome != "not_asked":
        found.append(_line(by_name["model_points"], "files", "model_points"))
    recorded = document.get("assumptions")
    entries = {
        entry.get("name"): entry
        for entry in (recorded if isinstance(recorded, list) else ())
        if isinstance(entry, dict)
    }
    untied: list[str] = []
    held = 0
    tied = 0
    for line in report.checks:
        if line.name != "assumptions":
            continue
        if line.outcome == "agree":
            held += _TABLE_LINE.match(line.against) is not None
            continue
        named = _TABLE_LINE.match(line.against)
        if named is None:
            # A line about no one table: a file given that names none.
            found.append(_line(line, "files", "assumptions"))
            continue
        table = named.group("name")
        if line.outcome == "disagree" or _held_to_a_file(entries.get(table)):
            found.append(_line(line, "files", table))
        elif not graph_agrees:
            untied.append(table)
        else:
            tied += 1
    if untied:
        # One line for every table that names no file: each waits on the
        # graph rebuild, which is check 3's, and the cause is named there.
        found.append(
            _check(
                "files",
                "not_checked",
                f"{_counted_tables(len(untied))} name no file ({', '.join(untied)}), "
                "and the model run again does not rebuild the recorded graph (check "
                "3), so nothing ties their content to the record.",
                untied[0],
                because=CHECKS.index("sources") + 1,
            )
        )
    worst = _worst("files", found)
    if worst.outcome != "passed":
        return worst
    # Ruled 2026-11-24: a pass says what it compared.
    return _check("files", "passed", _what_check_2_held(entries, held, tied))


def _what_check_2_held(entries: Collection[object], held: int, tied: int) -> str:
    """Return how many tables check 2 held to their files, or that there were none."""
    if not entries:
        return "no table recorded"
    files = "table held to its file" if held == 1 else "tables held to their files"
    graph = f" · {tied} tied by the graph rebuild" if tied else ""
    return f"{held} {files}{graph}"


def _counted_tables(count: int) -> str:
    """Return "1 table or join" or "N tables and joins"."""
    return "1 table or join" if count == 1 else f"{count} tables and joins"


def check_sources(
    report: VerificationReport, idiom: Sequence[Finding] | None
) -> AuditCheck:
    """Return check 3: every number has a source, from verify's holes and graph.

    A step the engine cannot see into is also an idiom finding; where the
    idiom theme found one, this check points at its line.
    """
    opaque = next(
        (finding.where for finding in idiom or () if finding.code in {"I1", "I2"}),
        None,
    )
    found = [
        _check("sources", one.outcome, one.detail, opaque or one.where)
        if one.outcome != "passed"
        else one
        for one in _lines(report, _SOURCES, "sources")
    ]
    return _worst("sources", found)


def check_repeat(report: DiffReport) -> AuditCheck:
    """Return check 4: a second run gives the same record.

    The same calculation and the same results, not the same bytes: the
    creation time is inside the seal, and diff never compares it.
    """
    before, after = report.compared
    if report.source is not None:
        return _check(
            "repeat",
            "failed",
            "The model's source changed between the two runs.",
            report.source.path,
        )
    # A changed input first, then a changed calculation, then changed
    # results: a table or the policy data that moved is the cause of the
    # calculations and the results that moved with it.
    inputs = [data for data in report.data if data.kind != "results"]
    results = [data for data in report.data if data.kind == "results"]
    for data in inputs:
        return _changed(data)
    for change in report.calculations:
        return _check(
            "repeat",
            "failed",
            f"The second run's calculation {change.node} is not the first's "
            f"({change.kind}).",
            change.column or change.node,
        )
    for data in results:
        return _changed(data)
    if before.graph_fingerprint != after.graph_fingerprint:
        return _check(
            "repeat",
            "failed",
            f"The second run's graph is {after.graph_fingerprint}, the first's "
            f"{before.graph_fingerprint}.",
            "graph_fingerprint",
        )
    return _check("repeat", "passed")


def _changed(data: DataChange) -> AuditCheck:
    """Return check 4 failed on one input or the results, as diff names it."""
    named = f" {data.name}" if data.name else ""
    return _check(
        "repeat",
        "failed",
        f"The second run's {data.kind}{named} is not the first's: "
        f"{data.before} then {data.after}.",
        data.name or data.kind,
    )


def _said(raised: BaseException) -> str:
    """Return an exception as one line: its type, and its message's first line."""
    message = str(raised).strip().splitlines()
    return (
        f"{type(raised).__name__}: {message[0]}" if message else type(raised).__name__
    )


def _or_not_checked(
    names: Sequence[CheckName], make: Callable[[], tuple[AuditCheck, ...]]
) -> tuple[AuditCheck, ...]:
    """Return ``make()``, or those checks not checked where it raises."""
    try:
        return make()
    except Exception as raised:  # noqa: BLE001 -- a check that cannot be made is said
        return tuple(
            _check(name, "not_checked", f"it could not be made: {_said(raised)}")
            for name in names
        )


def audit_the_model(
    code_path: Path,
    policy_data: Path,
    *,
    folders: Sequence[Path],
    idiom: Sequence[Finding] | None,
) -> AuditFacts:
    """Run the four checks on the model, in a temporary folder removed after.

    Args:
        code_path: The model's entry file.
        policy_data: The policies.
        folders: Where ``audit verify`` looks for the assumption tables.
        idiom: The idiom theme's findings, where it ran.

    Returns:
        The four checks, the audit's time and the process's peak after it.

    """
    started = time.perf_counter()

    def done(
        checks: tuple[AuditCheck, ...],
        reason: str | None = None,
        model: ModelIdentities | None = None,
    ) -> AuditFacts:
        return AuditFacts(
            checks, time.perf_counter() - started, peak_bytes(), reason, model
        )

    with tempfile.TemporaryDirectory(prefix="gspio-grade-audit-") as folder:
        here = Path(folder)
        try:
            first = export_the_run(
                code_path,
                policy_data,
                results=here / "first.parquet",
                output=here / "first.json",
            )
        except Exception as raised:  # noqa: BLE001 -- a model that cannot be exported is said
            reason = f"the model did not run in the audit's export: {_said(raised)}"
            return done(
                tuple(_check(name, "not_checked", reason) for name in CHECKS), reason
            )
        # Both runs first, then the checks: each reads the files as they
        # stand after the second run, as a reviewer holding them would.
        second: dict[str, object] | None = None
        second_failed = ""
        try:
            second = export_the_run(
                code_path,
                policy_data,
                results=here / "second.parquet",
                output=here / "second.json",
            )
        except Exception as raised:  # noqa: BLE001 -- said as check 4 not checked
            second_failed = _said(raised)
        graph_agrees = False

        def verified() -> tuple[AuditCheck, ...]:
            nonlocal graph_agrees
            report = verify_artifact(
                first,
                results=here / "first.parquet",
                model_points=policy_data,
                model=code_path,
                assumptions=list(dict.fromkeys(folders)),
            )
            graph_agrees = _the_graph_agrees(report)
            return check_files(report, first), check_sources(report, idiom)

        files, sources = _or_not_checked(("files", "sources"), verified)
        # After verify: a column of values handed over is tied to the record
        # by the graph rebuild alone.
        (sealed,) = _or_not_checked(
            ("sealed",),
            lambda: (
                check_sealed(
                    validate_artifact(
                        first, deep=True, book=book_from_file(policy_data)
                    ),
                    validate_artifact(first),
                    handed_over=_handed_over_in(first),
                    graph_agrees=graph_agrees,
                ),
            ),
        )
        repeat = (
            _check(
                "repeat",
                "not_checked",
                f"the second run did not finish: {second_failed}",
            )
            if second is None
            else _or_not_checked(
                ("repeat",), lambda: (check_repeat(diff_artifacts(first, second)),)
            )[0]
        )
        return done((sealed, files, sources, repeat), model=of_the_audit_file(first))


def audit_budget_bytes() -> int:
    """Return the memory the audit's export may take: the run's own budget."""
    return _auto_batch.memory_budget_bytes(_memory.DEFAULTS.target_memory_fraction)


def projected_export_bytes(
    cost: _BatchCost | None, *, run_peak: int | None, policies: int
) -> int | None:
    """Project the audit export's peak for ``policies``, or None with nothing to go on.

    The export runs the book whole, so it is priced as one batch of every
    policy on the run's own cost line -- what the trial batches measured --
    or, where none ran, as the run's own peak; either times the factor
    between an export's peak and a run's (ruled 2026-11-24).
    """
    if cost is not None:
        return int(EXPORT_FACTOR * (cost.fixed_bytes + policies * cost.per_policy))
    if run_peak is not None:
        return int(EXPORT_FACTOR * run_peak)
    return None


def the_run_s_cost(sizing: RunSizing | None) -> _BatchCost | None:
    """Return the cost line the run's trial batches drew, or None where none ran."""
    if sizing is None or not sizing.seeds:
        return None
    return _the_cost_of_a_batch(sizing.seeds)


def trial_cost(
    code_path: Path, policy_data: Path
) -> tuple[_BatchCost | None, int | None]:
    """Run the sizer's trial batches alone; return their cost line and budget.

    Ruled 2026-11-24.

    ``--only audit`` makes no run of its own, so the export's peak is
    projected from the trial batches the run would have taken, against the
    budget they were sized to. A model the trials cannot run is left to the
    export to say so.
    """
    try:
        book = with_integers_as_i64(read_model_points(policy_data).collect())
        model = load_model_from_path(code_path, "main")
        sized = _auto_sizing(
            ModelRunConfig(
                directory=code_path.parent,
                model_file=code_path.name,
                model_points_file=str(policy_data),
                mode="optimize",
            ),
            book,
            model,
        )
    except Exception:  # noqa: BLE001 -- the export says why the model cannot run
        return None, None
    cost = _the_cost_of_a_batch(sized.seeds) if sized.seeds else None
    return cost, sized.budget_bytes


def too_large(projected: int | None, budget: int, policies: int) -> str | None:
    """Return why the audit is not run on this book, or None where it fits."""
    if projected is None or projected <= budget:
        return None
    # A one-policy book has no smaller sample to grade (ruled 2026-11-24).
    way_out = (
        "it needs a machine with more free memory"
        if policies <= 1
        else "grade the audit on a sample with --only audit"
    )
    return (
        f"its export runs the {policies:,}-policy book whole and would need about "
        f"{projected / _GB:,.1f} GB against a {budget / _GB:,.1f} GB budget; "
        f"{way_out}"
    )
