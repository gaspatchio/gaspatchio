# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The grade's report: one first line, a line for each theme, the findings.

The first line answers one question -- can this model be relied on in
place of the one it came from -- with ``YES``, ``NO`` or ``NOT SHOWN``
(ruled 2026-11-16), the policies the answer rests on as "N of M" with M
from the tool that read the source and never invented, the tolerance, and
the share of values that match to rounding. Every theme prints a line every
time, in the order numbers, idiom, speed, audit; a theme not asked for says
so, so silence is never read as a pass. A preview: nothing about the text,
the JSON or the finding codes is promised.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Final, Literal

import polars as pl

from gaspatchio._canonical import short_fingerprint
from gaspatchio._cli_contract import Status
from gaspatchio._version import package_version

from ._delivery import KEPT
from ._rule import TOLERANCE, largest_first
from ._speed import about

if TYPE_CHECKING:
    from collections.abc import Sequence

    from ._audit import AuditCheck, AuditFacts
    from ._delivery import GradeTotals
    from ._idiom import IdiomScan
    from ._rule import Compared
    from ._speed import SpeedFacts

__all__ = [
    "THEMES",
    "Breadth",
    "Finding",
    "GradeReport",
    "ModelIdentities",
    "breadth_of",
    "grade_report",
    "numbers_not_asked",
    "with_audit",
    "with_idiom",
    "with_model",
    "with_speed",
]

THEMES: Final = ("numbers", "idiom", "speed", "audit")
"""The four themes, in the order their lines print."""

_NOT_ASKED: Final = "not asked for"
# The audit runs only when asked (ruled 2026-11-16), so its line says how.
_AUDIT_NOT_ASKED: Final = "not asked for (--audit)"
# The themes a grade runs with no --only and no --audit.
_BY_DEFAULT: Final = frozenset(THEMES) - {"audit"}
# From ten times the source's values, N2 says so in words, not as a percentage.
_SHARE_SAID_IN_WORDS: Final = 10.0
# What a reader runs to see each audit check for themselves.
_VERIFY: Final = (
    "gspio audit verify A --results R --model MODEL --model-points POLICY_DATA"
)
_TO_SEE: Final = {
    "sealed": "gspio audit validate A --deep",
    "files": _VERIFY,
    "sources": _VERIFY,
    "repeat": "a second export, and gspio audit diff A A2",
}
# A policy-data column with at most this many values is described by them;
# a numeric one with more, by its range.
_FEW: Final = 12
# How many of the largest differences the text form prints.
_LARGEST: Final = 10
_PAD: Final = 9
_MB: Final = 2**20
_GB: Final = 2**30


@dataclass(frozen=True, slots=True)
class Finding:
    """One thing the grade found, coded as ruff codes its rules."""

    code: str
    name: str
    decides: bool
    where: str
    message: str
    count: int = 1
    theme: str = "numbers"

    def document(self) -> dict[str, object]:
        """Return the finding as the JSON form carries it."""
        return {
            "code": self.code,
            "name": self.name,
            "theme": self.theme,
            "decides": self.decides,
            "where": self.where,
            "count": self.count,
            "message": self.message,
        }


@dataclass(frozen=True, slots=True)
class Breadth:
    """How wide the evidence is, as facts: what the compared policies cover."""

    compared: int
    in_data: int
    covers: tuple[tuple[str, str], ...] = ()
    one_valued: tuple[str, ...] = field(default=())

    def line(self, variables: int, output_columns: int) -> str:
        """Return the breadth line the numbers theme prints."""
        parts = [f"{name} {cover}" for name, cover in self.covers]
        parts.append(f"{variables} of {output_columns} columns compared")
        return "breadth: " + " · ".join(parts)


@dataclass(frozen=True, slots=True)
class ModelIdentities:
    """Which model, over which policy data, the grade graded.

    Each is the string the model's audit file (``gspio audit export``)
    carries for the same model and policy data -- ``graph_fingerprint``,
    ``formulas_fingerprint``, ``model.source_sha`` and ``book.digest`` -- so a
    grade is tied to its audit file by equality, not by a reader's judgement.
    One that could not be taken is None, never a guess, and ``not_recorded``
    says why.
    """

    graph_fingerprint: str | None = None
    formulas_fingerprint: str | None = None
    source_sha: str | None = None
    book_digest: str | None = None
    not_recorded: str | None = "not taken by this grade"

    def _named(self) -> tuple[tuple[str, str | None], ...]:
        """Return each identity beside the short name the text line gives it."""
        return (
            ("graph", self.graph_fingerprint),
            ("formulas", self.formulas_fingerprint),
            ("source", self.source_sha),
            ("book", self.book_digest),
        )

    def line(self) -> str:
        """Return the text form's line: each identity short, and what is missing."""
        named = self._named()
        parts = [
            f"{name} {short_fingerprint(value)}"
            for name, value in named
            if value is not None
        ]
        missing = [name for name, value in named if value is None]
        if missing:
            parts.append(f"{', '.join(missing)} not recorded: {self.not_recorded}")
        return f"{'model':<{_PAD}}" + " · ".join(parts)

    def document(self) -> dict[str, str | None]:
        """Return the identities as the JSON form carries them, in full."""
        whole = all(value is not None for _, value in self._named())
        return {
            "graph_fingerprint": self.graph_fingerprint,
            "formulas_fingerprint": self.formulas_fingerprint,
            "source_sha": self.source_sha,
            "book_digest": self.book_digest,
            "not_recorded": None if whole else self.not_recorded,
        }


_NOT_TAKEN: Final = ModelIdentities()


@dataclass(frozen=True, slots=True)
class GradeReport:
    """The grade's answer and what it rests on, in the text and the JSON form."""

    answer: Literal["yes", "no", "not_shown"]
    reason: str
    numbers_status: Literal["passed", "failed", "not_checked"]
    numbers_line: tuple[str, ...]
    findings: tuple[Finding, ...]
    numbers: dict[str, object]
    policies: dict[str, int | None]
    non_matches: pl.DataFrame
    largest: tuple[str, ...]
    by_variable: tuple[str, ...]
    idiom: tuple[Finding, ...] | None = None
    asked: frozenset[str] = _BY_DEFAULT
    idiom_unread: str | None = None
    idiom_not_read: tuple[tuple[str, str], ...] = ()
    speed: SpeedFacts | None = None
    speed_unread: str | None = None
    audit: AuditFacts | None = None
    audit_unread: str | None = None
    model: ModelIdentities = _NOT_TAKEN

    @property
    def status(self) -> Status:
        """The exit status: 0 yes, 1 no, 4 not shown."""
        return {
            "yes": Status.ANSWERED,
            "no": Status.FINDING,
            "not_shown": Status.UNDECIDED,
        }[self.answer]

    def first_line(self) -> str:
        """Return the first line: the answer and the sentence it rests on."""
        word = {"yes": "YES", "no": "NO", "not_shown": "NOT SHOWN"}[self.answer]
        # Idiom findings are counted beside the answer and never change it
        # (ruled 2026-11-16).
        beside = (
            ""
            if self.idiom is None
            else f" · {_counted(len(self.idiom), 'idiom finding')}"
        )
        return f"{word}  {self.reason}{beside}"

    def text(self) -> str:
        """Return the report as the text form prints it."""
        word = {"passed": "reconciled", "failed": "not reconciled"}.get(
            self.numbers_status, "not checked"
        )
        lines = [self.first_line(), ""]
        if "numbers" in self.asked:
            head, *rest = self.numbers_line
            lines.append(f"{'numbers':<{_PAD}}{word:<16}{head}")
            lines.extend(f"{'':<{_PAD + 16}}{one}" for one in rest)
        else:
            lines.append(f"{'numbers':<{_PAD}}{'not checked':<16}{_NOT_ASKED}")
        if self.idiom is None:
            lines.append(
                f"{'idiom':<{_PAD}}{'not checked':<16}{self.idiom_unread or _NOT_ASKED}"
            )
        else:
            unread = (
                f" ({_counted(len(self.idiom_not_read), 'file')} not read)"
                if self.idiom_not_read
                else ""
            )
            lines.append(
                f"{'idiom':<{_PAD}}{_counted(len(self.idiom), 'finding'):<16}"
                f"{_by_code(self.idiom)}{unread}".rstrip()
            )
        lines.extend(self._speed_lines())
        lines.append(self._audit_line())
        # The build that graded, so a grade is read against it (ruled 2026-11-29).
        lines.append(f"{'version':<{_PAD}}gaspatchio {package_version()}")
        # Which model and policy data were graded, as its audit file names them.
        lines.append(self.model.line())
        everything = (*self.findings, *(self.idiom or ()))
        if everything:
            lines.extend(["", "findings"])
            lines.extend(
                f"  {f.code}  {'decides' if f.decides else 'listed '}  {f.where}"
                f" -- {f.message}"
                for f in everything
            )
        if self.by_variable:
            lines.extend(["", "by variable", *(f"  {one}" for one in self.by_variable)])
        if self.largest:
            lines.extend(
                ["", "largest differences", *(f"  {one}" for one in self.largest)]
            )
        return "\n".join(lines)

    def _speed_lines(self) -> list[str]:
        """Return the speed theme's lines: the grade's own run, said as such."""
        facts = self.speed
        if facts is None:
            return [
                f"{'speed':<{_PAD}}{'not checked':<16}{self.speed_unread or _NOT_ASKED}"
            ]
        peak = (
            "peak not measured"
            if facts.peak_bytes is None
            else f"peak {_memory(facts.peak_bytes)}"
        )
        run = (
            f"model {_seconds(facts.model_seconds)} (trial batches "
            f"{_seconds(facts.seeds_seconds)} · batches "
            f"{_seconds(facts.model_seconds - facts.seeds_seconds)}) · {peak} · "
            f"{facts.policies:,} {'policy' if facts.policies == 1 else 'policies'}"
        )
        lines = [
            f"{'speed':<{_PAD}}{'measured':<16}{run}",
            facts.layout,
            f"comparison {_seconds(facts.comparison_seconds)} · {facts.machine.said()}",
        ]
        projection = facts.projection
        if projection is not None:
            lines.append(
                f"time not projected: {projection.not_projected}"
                if projection.seconds is None
                else f"projected for gspio run -o of {facts.book_size:,} policies: "
                f"{about(projection.seconds)}, from the trial batches"
            )
        if facts.memory_not_projected is not None:
            lines.append(facts.memory_not_projected)
        return [lines[0], *(f"{'':<{_PAD + 16}}{one}" for one in lines[1:])]

    def _speed_theme(self) -> dict[str, object]:
        """Return the speed theme as the JSON form carries it."""
        facts = self.speed
        if facts is None:
            return {"status": "not_checked", "reason": self.speed_unread or _NOT_ASKED}
        projection = facts.projection
        projected = None if projection is None else projection.seconds
        return {
            "status": "reported",
            "model_seconds": facts.model_seconds,
            "seeds_seconds": facts.seeds_seconds,
            "batches_seconds": facts.model_seconds - facts.seeds_seconds,
            "comparison_seconds": facts.comparison_seconds,
            "peak_mb": None
            if facts.peak_bytes is None
            else round(facts.peak_bytes / _MB, 1),
            "policies": facts.policies,
            "book_size": facts.book_size,
            "layout": facts.layout,
            "machine": {
                "cores": facts.machine.cores,
                "memory_gb": round(facts.machine.memory_bytes / _GB, 1),
            },
            "projected_seconds": projected,
            "projection": None
            if projection is None or projected is None
            else {
                "of": "gspio run -o",
                "from": "trial batches",
                "fixed_seconds": projection.fixed_seconds,
                "seconds_per_policy": projection.seconds_per_policy,
                "batch": projection.batch,
                "seeds_seconds": projection.seeds_seconds,
                "startup_seconds": projection.startup_seconds,
            },
            "not_projected": None if projection is None else projection.not_projected,
            "memory_not_projected": facts.memory_not_projected,
            "startup_seconds": facts.startup_seconds,
        }

    def _audit_line(self) -> str:
        """Return the audit theme's line: how many of the four checks passed."""
        facts = self.audit
        if facts is None:
            why = self.audit_unread if "audit" in self.asked else None
            return f"{'audit':<{_PAD}}{'not checked':<16}{why or _AUDIT_NOT_ASKED}"
        missed = [one for one in facts.checks if one.outcome != "passed"]
        every = len(facts.checks)
        if not missed:
            by_name = {one.name: one.detail for one in facts.checks}
            said = (by_name.get("files"), by_name.get("sealed"))
            held = "".join(f" · {detail}" for detail in said if detail)
            return f"{'audit':<{_PAD}}{'passed':<16}{every} of {every} checks{held}"
        listed = ", ".join(
            f"{one.number} {one.name} ({one.outcome.replace('_', ' ')})"
            for one in missed
        )
        return (
            f"{'audit':<{_PAD}}{'failed':<16}{len(missed)} of {len(facts.checks)} "
            f"checks not passed: {listed}"
        )

    def _audit_theme(self) -> dict[str, object]:
        """Return the audit theme as the JSON form carries it."""
        facts = self.audit
        if facts is None:
            why = self.audit_unread if "audit" in self.asked else None
            return {"status": "not_checked", "reason": why or _AUDIT_NOT_ASKED}
        passed = all(one.outcome == "passed" for one in facts.checks)
        return {
            "status": "passed" if passed else "failed",
            "reason": facts.reason,
            "checks": [
                {
                    "check": one.number,
                    "name": one.name,
                    "outcome": one.outcome,
                    "detail": one.detail,
                    "because": one.because,
                }
                for one in facts.checks
            ],
            "seconds": facts.seconds,
            "peak_mb": None if facts.peak_bytes is None else facts.peak_bytes / _MB,
        }

    def _idiom_theme(self) -> dict[str, object]:
        """Return the idiom theme as the JSON form carries it."""
        if self.idiom is None:
            return {"status": "not_checked", "reason": self.idiom_unread or _NOT_ASKED}
        theme: dict[str, object] = {"status": "reported", "findings": len(self.idiom)}
        if self.idiom_not_read:
            theme["not_read"] = [
                {"file": file, "reason": reason} for file, reason in self.idiom_not_read
            ]
        return theme

    def document(self) -> dict[str, object]:
        """Return the report as the JSON form carries it."""
        listed = _finite(self.non_matches.head(KEPT))
        return {
            "format": "preview",
            "gaspatchio_version": package_version(),
            "model": self.model.document(),
            "answer": self.answer,
            "reason": self.reason,
            "tolerance_percent": TOLERANCE * 100,
            "match_share": self.numbers.get("match_share"),
            "policies": self.policies,
            "themes": {
                "numbers": {"status": self.numbers_status, **self.numbers}
                if "numbers" in self.asked
                else {"status": "not_checked", "reason": _NOT_ASKED},
                "idiom": self._idiom_theme(),
                "speed": self._speed_theme(),
                "audit": self._audit_theme(),
            },
            "findings": [
                finding.document() for finding in (*self.findings, *(self.idiom or ()))
            ],
            "non_matches": _not_matching(self.numbers)
            + _not_matching(self.numbers.get("totals")),
            "non_matches_listed": listed.height,
            "values": listed.to_dicts(),
        }


def breadth_of(
    book: pl.DataFrame, id_column: str | None, compared: frozenset[str]
) -> Breadth:
    """Describe what the compared policies cover of each policy-data column.

    The values present for a column of few, the range for a numeric one;
    named as one-valued where the compared policies hold one value and the
    policy data more than one. The id column is never described.
    """
    if id_column is None or id_column not in book.columns or not compared:
        return Breadth(compared=len(compared), in_data=book.height)
    ids = book[id_column].cast(pl.String)
    chosen = book.filter(ids.is_in(list(compared)))
    covers: list[tuple[str, str]] = []
    one_valued: list[str] = []
    for name in book.columns:
        if name == id_column or isinstance(
            book.schema[name], (pl.List, pl.Array, pl.Struct)
        ):
            continue
        column, held = chosen[name], book[name]
        if column.n_unique() == 1 and held.n_unique() > 1:
            one_valued.append(name)
        covers.append((name, _cover(column, held)))
    return Breadth(
        compared=len(compared),
        in_data=book.height,
        covers=tuple(covers),
        one_valued=tuple(one_valued),
    )


def grade_report(  # noqa: PLR0913 -- what the answer rests on, each a fact
    totals: GradeTotals | None,
    *,
    expected_given: bool,
    source_policies: int | None,
    source_tool: str | None,
    policies_in_data: int,
    model_failure: str | None,
    breadth: Breadth,
    totals_policies: int | None = None,
    not_stated: int = 0,
) -> GradeReport:
    """Return the report for a grade: its answer, its lines, its findings.

    Where the table holds book totals, they are compared beside the
    policies' own rows and counted apart; ``totals_policies`` is how many
    policies the writer said they cover. ``not_stated`` is how many
    positions of the source's timelines it stated nothing at.
    """
    policies: dict[str, int | None] = {
        "compared": 0 if totals is None else len(totals.compared_ids),
        "in_source": source_policies,
        "in_policy_data": policies_in_data,
    }
    if totals is not None and totals.has_book_totals:
        policies["totals_policies"] = totals_policies
    if model_failure is not None or not expected_given or totals is None:
        return _without_a_comparison(
            expected_given=expected_given,
            failure=model_failure,
            policies=policies,
        )
    findings = _findings(totals, breadth)
    deciding = [finding for finding in findings if finding.decides]
    book = totals.book_totals
    book_compared = book.match + book.within + book.over
    compared = totals.compared + book_compared
    # Both kinds of value count in the share that matches (reading 12).
    share = (totals.match + book.match) / compared if compared else 0.0
    # Rounded down, so a share short of every value never reads 100.0% on
    # the first line (ruled 2026-11-16); a yes now rests on every value
    # matching to rounding (ruled 2026-11-29), so a yes always reads 100.0%.
    shown = math.floor(share * 1_000) / 1_000
    totals_only = totals.has_book_totals and not totals.compared_ids
    on = (
        "on book totals only, no policy compared"
        if totals_only
        else _on(len(totals.compared_ids), source_policies)
    )
    tail = f"{on}, within {TOLERANCE:.0%} · {shown:.1%} of values match to rounding"
    if not compared:
        return _without_a_comparison(
            expected_given=True,
            failure="no value the table expects was compared",
            policies=policies,
        )
    if deciding:
        first = deciding[0]
        reason = f"{first.message.split(':')[0]}: {first.where} · {tail}"
        answer: Literal["yes", "no"] = "no"
    else:
        reason = f"reconciles to its source {tail}"
        answer = "yes"
    numbers: dict[str, object] = {
        "compared": totals.compared,
        "match": totals.match,
        "within_tolerance": totals.within,
        "over_tolerance": totals.over,
        "missing": totals.missing,
        "match_share": round(share, 6),
        "policy_totals_over": totals.policy_failures.height,
        "aggregate_over": totals.aggregate.over,
        "totals_compared": book_compared,
        "source_tool": source_tool,
        "breadth": {
            "covers": dict(breadth.covers),
            "one_valued": list(breadth.one_valued),
            "variables_compared": len(totals.variables),
            "output_columns": totals.output_columns,
        },
    }
    non_matches = totals.non_matches
    if totals.has_book_totals:
        numbers["on_book_totals_only"] = totals_only
        numbers["totals"] = {
            "compared": book_compared,
            "match": book.match,
            "within_tolerance": book.within,
            "over_tolerance": book.over,
            "missing": book.missing,
            "sums_over": sorted(set(book.policy_failures["variable"].to_list())),
        }
        non_matches = largest_first(
            pl.concat([non_matches, book.non_matches], how="vertical"),
            "policy",
            "variable",
            "period",
        )
    head = (
        f"{totals.compared:,} values · match {_matching(totals.match, totals.compared)}"
        f" · within tolerance {totals.within:,} · over tolerance {totals.over:,}"
    )
    lines = [head]
    if totals.has_book_totals:
        lines.append(
            f"book totals: {book_compared:,} values · match "
            f"{_matching(book.match, book_compared)} · within tolerance "
            f"{book.within:,} · over tolerance {book.over:,}"
        )
    if not non_matches.is_empty():
        lines.append("largest " + _difference(non_matches.row(0, named=True)))
    if not_stated:
        numbers["not_stated"] = not_stated
    lines.append(_breadth_line(totals, breadth, not_stated))
    if source_tool is None:
        lines.append("source count not stated")
    return GradeReport(
        answer=answer,
        reason=reason,
        numbers_status="failed" if deciding else "passed",
        numbers_line=tuple(lines),
        findings=tuple(findings),
        numbers=numbers,
        policies=policies,
        non_matches=non_matches,
        largest=tuple(
            _difference(row) for row in non_matches.head(_LARGEST).iter_rows(named=True)
        ),
        by_variable=tuple(
            f"{variable}  match {match:,} · within {within:,} · over {over:,}"
            + (f" (missing {missing:,})" if missing else "")
            for variable, match, within, over, missing in totals.by_variable.iter_rows()
        ),
    )


def numbers_not_asked(policies_in_data: int | None) -> GradeReport:
    """Return the report of a grade the numbers were not asked of (``--only``).

    Its first line keeps its rule: what has not compared the numbers has not
    shown that the model can stand in for its source.
    """
    return GradeReport(
        answer="not_shown",
        reason="the numbers were not compared: not asked for (--only)",
        numbers_status="not_checked",
        numbers_line=(_NOT_ASKED,),
        findings=(),
        numbers={},
        policies={"compared": 0, "in_source": None, "in_policy_data": policies_in_data},
        non_matches=pl.DataFrame(),
        largest=(),
        by_variable=(),
        asked=_BY_DEFAULT - {"numbers"},
    )


def with_idiom(
    report: GradeReport,
    scan: IdiomScan | None,
    asked: frozenset[str],
    *,
    failure: str | None = None,
) -> GradeReport:
    """Return ``report`` with the idiom theme and the themes asked for.

    ``scan`` is None where the theme was not asked for, or ``failure`` says
    why the scan could not be made. A scan whose entry file could not be read
    reports the theme as not checked, saying why; a scan never takes the
    numbers' answer away.
    """
    if scan is None or scan.entry_unread is not None:
        unread = failure if scan is None else scan.entry_unread
        return replace(report, asked=asked, idiom_unread=unread)
    findings = tuple(
        Finding(
            one.code,
            _IDIOM_NAMES[one.code],
            decides=False,
            where=f"{one.file}:{one.line}",
            message=one.message,
            theme="idiom",
        )
        for one in scan.findings
    )
    return replace(
        report,
        idiom=findings,
        asked=asked,
        idiom_not_read=tuple(scan.not_read),
    )


_IDIOM_NAMES: Final = {"I1": "opaque-step", "I2": "loop-over-data"}


def with_speed(
    report: GradeReport,
    facts: SpeedFacts | None,
    *,
    unread: str | None = None,
) -> GradeReport:
    """Return ``report`` with the speed theme: its facts, or why there are none.

    Speed is facts only (ruled 2026-11-16): nothing here changes the first
    line or adds a finding.
    """
    return replace(report, speed=facts, speed_unread=unread)


def with_model(report: GradeReport, identities: ModelIdentities) -> GradeReport:
    """Return ``report`` naming the model and policy data it graded.

    Facts only: nothing here changes the first line or adds a finding.
    """
    return replace(report, model=identities)


def with_audit(
    report: GradeReport,
    facts: AuditFacts | None,
    *,
    unread: str | None = None,
) -> GradeReport:
    """Return ``report`` with the audit theme, its findings and its answer.

    A failed check, or one that could not be checked, turns the first line
    to no (ruled 2026-11-16), with or without expected values: a known
    failure beats "not shown". Where the numbers failed too, their reason
    comes first. ``facts`` is None where the audit was not asked for, or
    ``unread`` says why it could not run.
    """
    if facts is None and unread is None:
        return report
    missed = (
        ()
        if facts is None
        else tuple(one for one in facts.checks if one.outcome != "passed")
    )
    report = replace(
        report,
        audit=facts,
        audit_unread=unread,
        findings=(*report.findings, *(_audit_finding(one) for one in missed)),
    )
    if facts is not None and not missed:
        return report
    # The first line names a cause: a check that could not be made only
    # because another could not comes after it.
    first = next((one for one in missed if one.because is None), None) or (
        missed[0] if missed else None
    )
    clause = (
        f"audit not checked: {unread}"
        if first is None
        else f"audit check {first.number} ({first.name}) "
        f"{'failed' if first.outcome == 'failed' else 'could not be checked'}: "
        f"{first.detail}"
    )
    reason = f"{report.reason}; {clause}" if report.answer == "no" else clause
    return replace(report, answer="no", reason=reason)


def _audit_finding(check: AuditCheck) -> Finding:
    """Return a check that did not pass as the finding that decides the answer."""
    word = "failed" if check.outcome == "failed" else "not-checked"
    return Finding(
        f"A{check.number}",
        f"{check.name}-{word}",
        decides=True,
        where=check.where or check.name,
        message=(
            f"{check.detail} To see it: gspio audit export MODEL POLICY_DATA "
            f"--profile executable --results R -o A, then {_TO_SEE[check.name]}."
        ),
        theme="audit",
    )


def _seconds(seconds: float) -> str:
    """Return a measured time as the speed line prints it."""
    return f"{seconds:,.1f} s" if seconds < 10 else f"{seconds:,.0f} s"  # noqa: PLR2004 -- tenths below ten seconds


def _memory(size: int) -> str:
    """Return a peak in MB below a GB, otherwise in GB to a tenth."""
    return f"{size / _MB:,.0f} MB" if size < _GB else f"{size / _GB:,.1f} GB"


def _by_code(findings: Sequence[Finding]) -> str:
    """Return the findings counted by code: ``I1 1 · I2 2``."""
    codes = sorted({finding.code for finding in findings})
    return " · ".join(
        f"{code} {sum(1 for one in findings if one.code == code)}" for code in codes
    )


def _without_a_comparison(
    *, expected_given: bool, failure: str | None, policies: dict[str, int | None]
) -> GradeReport:
    """Return the report of a grade that compared nothing: no, or not shown."""
    if failure is not None and expected_given:
        answer: Literal["no", "not_shown"] = "no"
        reason = f"the model did not run: {failure}"
        line = f"not compared: the model did not run: {failure}"
    elif failure is not None:
        answer, reason = (
            "not_shown",
            f"the numbers were not compared: the model did not run: {failure}",
        )
        line = "no expected values were given"
    else:
        answer, reason = (
            "not_shown",
            "the numbers were not compared: no expected values were given (--expected)",
        )
        line = "no expected values were given"
    return GradeReport(
        answer=answer,
        reason=reason,
        numbers_status="failed" if answer == "no" else "not_checked",
        numbers_line=(line,),
        findings=(),
        numbers={},
        policies=policies,
        non_matches=pl.DataFrame(),
        largest=(),
        by_variable=(),
    )


def _findings(totals: GradeTotals, breadth: Breadth) -> list[Finding]:
    """Return the numbers theme's findings, the deciding ones first."""
    found: list[Finding] = []
    rows = totals.non_matches
    over = rows.filter(pl.col("class") == "over")
    missing = rows.filter(pl.col("class") == "missing")
    within = rows.filter(pl.col("class") == "within")
    book = totals.book_totals
    book_rows = book.non_matches
    counted_over = totals.over - totals.missing
    if counted_over:
        found.append(
            Finding(
                "N1",
                "over-tolerance",
                decides=True,
                where=_where(over.row(0, named=True)) if over.height else "",
                count=counted_over,
                message=(
                    f"{_counted(counted_over, 'value')} over tolerance: the model "
                    "differs from "
                    "its source by more than 1% of the value (or of the floor), or, "
                    "on a line the source states as zero, beyond rounding. "
                    "Find what differs on the largest, then run again"
                ),
            )
        )
    missing = pl.concat(
        [missing, book_rows.filter(pl.col("class") == "missing")], how="vertical"
    )
    missing_count = totals.missing + book.missing
    if missing_count:
        found.append(
            Finding(
                "N4",
                "missing-from-output",
                decides=True,
                where=_where(missing.row(0, named=True)) if missing.height else "",
                count=missing_count,
                message=(
                    f"{_counted(missing_count, 'value')} the table expects not in "
                    "the model's output: a policy, a period or a value (null, NaN, "
                    "infinity) the model does not give" + _not_given(totals)
                ),
            )
        )
    failing = largest_first(totals.policy_failures, "policy", "variable")
    if failing.height:
        policy, variable, share = failing.row(0)
        lines = _counted(failing.height, "line")
        # The share divides by the source's values summed, so a line whose
        # values sum to almost nothing gives a share hundreds of digits long.
        by = (
            f"by {share:.2%} of the values"
            if share < _SHARE_SAID_IN_WORDS
            else "by more than ten times the source's values"
        )
        found.append(
            Finding(
                "N2",
                "policy-total-over-tolerance",
                decides=True,
                where=f"{variable}, policy {policy}",
                count=failing.height,
                message=(
                    f"{lines} of a policy over tolerance in total: the differences "
                    f"lean one way, {by} on the largest -- "
                    "a bias the values' own measures may not show"
                ),
            )
        )
    aggregate = totals.aggregate
    if aggregate.over:
        first = aggregate.non_matches.filter(pl.col("class") == "over")
        found.append(
            Finding(
                "N3",
                "aggregate-over-tolerance",
                decides=True,
                where=_where(first.row(0, named=True), policy=False)
                if first.height
                else "",
                count=aggregate.over,
                message=(
                    f"{_counted(aggregate.over, 'value')} of the compared "
                    "policies' total over tolerance: "
                    "summed over the policies compared, the model leans from its "
                    "source by more than 1%"
                ),
            )
        )
    found.extend(_sums_over(aggregate, "N10"))
    found.extend(_book_totals_over(book))
    within = pl.concat(
        [within, book_rows.filter(pl.col("class") == "within")], how="vertical"
    )
    within_count = totals.within + book.within
    if within_count:
        # A value close and not equal decides (ruled 2026-11-29): no correct
        # model graded has had one, and a real error under 1% reads as one.
        found.append(
            Finding(
                "N5",
                "within-tolerance",
                decides=True,
                where=_where(within.row(0, named=True)) if within.height else "",
                count=within_count,
                message=(
                    f"{_counted(within_count, 'value')} within tolerance but not "
                    "equal to rounding: "
                    + _what_the_close_values_show(
                        totals, decides_alone=not any(f.decides for f in found)
                    )
                ),
            )
        )
    if breadth.compared == 1:
        found.append(
            Finding(
                "N6",
                "one-policy-compared",
                decides=False,
                where="policies",
                message=(
                    "one policy compared: the answer rests on it alone; give "
                    "expected values for more policies to show more of the model"
                ),
            )
        )
    found.extend(
        Finding(
            "N7",
            "one-value-across-the-compared",
            decides=False,
            where=name,
            message=(
                f"every policy compared has one {name}, and the policy data holds "
                f"more: the model's other {name} values were not shown"
            ),
        )
        for name in breadth.one_valued
    )
    return found


def _what_the_close_values_show(totals: GradeTotals, *, decides_alone: bool) -> str:
    """Return what N5 says of the values within tolerance and not matching.

    Ruled 2026-11-26. Where N5 is the only finding that decides (ruled
    2026-11-29; before, where the numbers passed), a variable whose every
    such value, held to the source one period earlier or later, matches it
    to rounding is named with that match and the count of values it rests
    on (ruled 2026-11-27): what the numbers show, never its cause. Every
    other variable's close values get the plain warning, which is all they
    get beside a value over tolerance.
    """
    book = totals.book_totals
    close = sorted(
        {
            variable
            for counts in (totals.by_variable, book.by_variable)
            for variable, within in counts.select("variable", "within").iter_rows()
            if within
        }
    )
    shifts = (
        pl.concat([totals.shifts, book.shifts], how="vertical")
        .group_by("variable", "direction")
        .agg(pl.col("compared", "matched").sum())
        .filter((pl.col("compared") > 0) & (pl.col("matched") == pl.col("compared")))
    )
    moved: dict[str, list[tuple[str, int]]] = {}
    for variable, direction, compared in shifts.select(
        "variable", "direction", "compared"
    ).iter_rows():
        moved.setdefault(variable, []).append((direction, compared))
    named = [variable for variable in close if decides_alone and variable in moved]
    # The count is stated, so a match resting on one value reads as one
    # (ruled 2026-11-27): a floor error moving one value a variable was
    # named as a shift on nothing more.
    said = [
        f"{variable} matches the source one period "
        + " and ".join(
            f"{direction} at {_compared_values(compared)}"
            for direction, compared in sorted(moved[variable])
        )
        for variable in named
    ]
    if len(named) < len(close):
        plain = (
            "close and not equal is how a timing or convention error under 1% "
            "reads, so check them"
        )
        said.append(f"on the others, {plain}" if named else plain)
    return "; ".join(said)


def _compared_values(count: int) -> str:
    """Return how many values a one-period match rests on, in words."""
    return "the one value compared" if count == 1 else f"all {count:,} values compared"


def _breadth_line(totals: GradeTotals, breadth: Breadth, not_stated: int) -> str:
    """Return the breadth line, with the gaps the source left and a total's limit."""
    said = [breadth.line(len(totals.variables), totals.output_columns)]
    if not_stated:
        said.append(f"the source states no value at {not_stated:,} positions")
    if totals.has_book_totals:
        said.append("a book total shows an error only above 1% of the book's figure")
    return " · ".join(said)


def _book_totals_over(book: Compared) -> list[Finding]:
    """Return N8 for the book totals over per value, N9 for those over on their sum.

    Each counts one kind of thing (ruled 2026-11-19, C): N8 the totals, N9
    the variables whose totals lean one way along the timeline.
    """
    found: list[Finding] = []
    values_over = book.over - book.missing
    if values_over:
        over = book.non_matches.filter(pl.col("class") == "over")
        found.append(
            Finding(
                "N8",
                "book-total-over-tolerance",
                decides=True,
                where=_where(over.row(0, named=True)) if over.height else "",
                count=values_over,
                message=(
                    f"{_counted(values_over, 'book total')} over tolerance: summed "
                    "over every policy in the policy data, the model differs from "
                    "the source's total by more than 1%, or a total the source states "
                    "as zero beyond rounding -- check the policies the "
                    "table does not compare"
                ),
            )
        )
    found.extend(_sums_over(book, "N9"))
    return found


def _sums_over(compared: Compared, code: str) -> list[Finding]:
    """Return N9 or N10: the variables whose summed timeline leans over tolerance.

    N9 is a book total's timeline, N10 the aggregate's over the policies
    compared. Each value of such a timeline can be within tolerance while
    the differences, all leaning one way, add up to more than 1% of it; the
    message says so only where no value of those timelines is over.
    """
    sums = sorted(set(compared.policy_failures["variable"].to_list()))
    if not sums:
        return []
    book = code == "N9"
    plural = "s" if len(sums) > 1 else ""
    return [
        Finding(
            code,
            "book-total-sum-over-tolerance" if book else "aggregate-sum-over-tolerance",
            decides=True,
            where=f"{sums[0]}, book total" if book else sums[0],
            count=len(sums),
            message=(
                f"the sum along {', '.join(sums)}'s timeline{plural} over "
                "tolerance: "
                + (
                    "summed over every policy in the policy data"
                    if book
                    else "summed over the policies compared"
                )
                + ", the model leans from its source by more than 1% in total"
                + (
                    ""
                    if _any_over(compared, sums)
                    else ", though no single value of it does"
                )
            ),
        )
    ]


def _any_over(compared: Compared, variables: list[str]) -> bool:
    """Whether any value of ``variables`` is over tolerance in ``compared``."""
    over = compared.non_matches.filter(
        (pl.col("class") == "over") & pl.col("variable").is_in(variables)
    )
    return over.height > 0


def _not_given(totals: GradeTotals) -> str:
    """Name the policies the output lacked, which leave no book total whole."""
    if not totals.not_given_count:
        return ""
    shown = ", ".join(repr(policy) for policy in totals.not_given)
    more = totals.not_given_count - len(totals.not_given)
    named = shown if more <= 0 else f"{shown} and {more:,} more"
    noun = "policy" if totals.not_given_count == 1 else "policies"
    return (
        f" -- the output holds no row for {noun} {named}, so no book total is "
        "the whole book's"
    )


def _matching(match: int, compared: int) -> str:
    """Return the share of ``compared`` that matches, rounded down, as a percent."""
    share = match / compared if compared else 0.0
    return f"{math.floor(share * 1_000) / 1_000:.1%}"


def _not_matching(counts: object) -> int:
    """Return the values within or over tolerance a set of counts holds."""
    if not isinstance(counts, dict):
        return 0
    return sum(
        count
        for count in (counts.get("within_tolerance"), counts.get("over_tolerance"))
        if isinstance(count, int)
    )


def _on(compared: int, in_source: int | None) -> str:
    """Return "on N of M policies", or the words for a count no tool stated."""
    if in_source is None:
        noun = "policy" if compared == 1 else "policies"
        return f"on {compared:,} {noun} compared, source count not stated"
    # "1 of 1 policies", as ruled (2026-11-16).
    return f"on {compared:,} of {in_source:,} policies"


def _where(row: dict[str, object], *, policy: bool = True) -> str:
    """Name a value's place: its variable, policy and period."""
    parts = [str(row["variable"])]
    if policy:
        parts.append(
            "book total" if row["policy"] is None else f"policy {row['policy']}"
        )
    if row["period"] is not None:
        parts.append(f"period {row['period']}")
    return ", ".join(parts)


def _difference(row: dict[str, object]) -> str:
    """Describe one difference: where, the two values, its share and scale."""
    share = row["share"]
    shown = "missing" if share is None else f"{float(share):.2%} of its measure"  # type: ignore[arg-type]
    return (
        f"{shown}: {_where(row)} · expected {row['expected']} · model {row['model']}"
        f" · scale {row['scale']}"
    )


def _cover(column: pl.Series, held: pl.Series) -> str:
    """Describe what ``column`` covers of ``held``."""
    values = column.drop_nulls().unique().sort()
    if held.dtype.is_numeric() and held.n_unique() > _FEW:
        return f"{values.min()!s} to {values.max()!s}"
    shown = " ".join(str(one) for one in values.to_list()[:_FEW])
    all_values = held.drop_nulls().n_unique()
    return shown if values.len() == all_values else f"{shown} (of {all_values})"


def _counted(count: int, noun: str) -> str:
    """Return ``count`` and ``noun``, the noun in the plural where it is not 1."""
    return f"{count:,} {noun}" + ("" if count == 1 else "s")


def _finite(rows: pl.DataFrame) -> pl.DataFrame:
    """Return ``rows`` with every NaN or infinity as null: the JSON is strict JSON."""
    numbers = [name for name, kind in rows.schema.items() if kind.is_float()]
    return rows.with_columns(
        pl.col(name).fill_nan(None).replace([math.inf, -math.inf], None)
        for name in numbers
    )
