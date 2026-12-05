# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A name read at two periods in one formula says both periods.

``af.change = af.reserve - af.reserve.projection.previous_period()`` reads the
reserve twice: at the period being computed and one period back. A missing
``offset`` means "the period being computed" everywhere else in the file, so a
record writing one entry with no offset for that formula said it read this
period only -- and changing the lag to ``next_period`` left the record exactly
as it was. So the narrowing facet writes one ``transformations`` entry per
distinct offset the formula read the name at: the entry with no ``offset``
first (this period), then each distance in ascending order. A missing offset
then means "this period" and nothing else.

The facet is outside every fingerprint (it is no part of a node's canonical
bytes, and ``reads`` -- what the Merkle fold reads -- still names each source
once), so no digest moves; the document seal does, because it is taken over
the whole file.
"""

from __future__ import annotations

import datetime
import json
from typing import TYPE_CHECKING, Any, Final

import polars as pl
from typer.testing import CliRunner

from gaspatchio import ActuarialFrame
from gaspatchio._semantic.ir import BinOp, Call, Col, Lit
from gaspatchio.cli import app
from gaspatchio.frame.graph import GraphExporter, validate_artifact
from gaspatchio.frame.graph.edges import (
    AGGREGATION,
    TRANSFORMATION,
    Periods,
    ReadClaim,
    ReadWay,
    classify_reads,
    stronger,
)
from tests.test_cli_artifact import _needle, _unwrapped

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

_FACET: Final[str] = "gaspatchio_column_transformation"

# The model's digest on the producer that wrote one entry for a two-period
# read. Pinned rather than recomputed: the claim is that saying both periods
# changes what the file says about the model, not the model.
_GRAPH_FINGERPRINT: Final[str] = (
    "sha256:7c71223b04a3df85e9968c9ce05f6cfcea9f812c988978ac494dc9dc1b4e9a5f"
)

_NOW: Final[dict[str, str]] = {"type": "DIRECT", "subtype": "TRANSFORMATION"}


def _at(offset: int) -> dict[str, Any]:
    """Return the narrowing of a value read ``offset`` periods away."""
    return {**_NOW, "offset": offset}


def _run(define: Callable[[ActuarialFrame], None]) -> ActuarialFrame:
    """Return a four-month run of ``a`` = 0, 1, 2, 3 with ``define`` applied."""
    frame = ActuarialFrame(pl.DataFrame({"policy_id": ["A"], "base": [10.0]}))
    af = frame.projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=4, frequency="monthly"
    )
    af.a = af.month * 1.0 + af.base
    define(af)
    return af


def _exported(af: ActuarialFrame) -> dict[str, Any]:
    """Return the artifact ``af`` exports, parsed back from the wire."""
    artifact: dict[str, Any] = json.loads(GraphExporter(af).export())
    return artifact


def _reads(artifact: dict[str, Any], column: str) -> dict[str, list[dict[str, Any]]]:
    """Return how the live ``column`` read each source, by source column."""
    (node,) = [
        entry
        for entry in artifact["nodes"]
        if entry["column"] == column and entry["id"] == f"{column}@1"
    ]
    return {
        read["source"].split("@")[0]: read["transformations"]
        for read in node["facets"][_FACET]["reads"]
    }


def _difference_over(
    lag: Callable[[Any], Any],
) -> Callable[[ActuarialFrame], None]:
    """Return a model step ``change = a - lag(a)``."""

    def define(af: ActuarialFrame) -> None:
        af.change = af.a - lag(af.a)

    return define


def _previous(column: Any) -> Any:  # noqa: ANN401
    return column.projection.previous_period(fill_value=0.0)


def _next(column: Any) -> Any:  # noqa: ANN401
    return column.projection.next_period(fill_value=0.0)


# --- the ruled shape --------------------------------------------------------


def test_a_read_at_this_period_and_the_last_writes_both() -> None:
    """``a - a.previous_period()``: one entry with no offset, one at -1."""
    artifact = _exported(_run(_difference_over(_previous)))

    assert _reads(artifact, "change") == {"a": [_NOW, _at(-1)]}


def test_changing_the_lag_changes_the_record() -> None:
    """``next_period`` in place of ``previous_period`` is a different read.

    The record used to be identical for the two, so a lag change was
    invisible to anyone comparing reads. Now the facet, and the precedents
    answer read off the file, both say which way the lag runs.
    """
    behind = _exported(_run(_difference_over(_previous)))
    ahead = _exported(_run(_difference_over(_next)))

    assert _reads(ahead, "change") == {"a": [_NOW, _at(1)]}
    assert _reads(ahead, "change") != _reads(behind, "change")


def test_the_precedents_answer_says_which_way_the_lag_runs(tmp_path: Path) -> None:
    """``gspio audit precedents --json`` reads the facet, so it differs too."""
    answers = []
    for name, lag in (("behind", _previous), ("ahead", _next)):
        written = tmp_path / f"{name}.json"
        written.write_text(GraphExporter(_run(_difference_over(lag))).export())
        result = CliRunner().invoke(
            app, ["audit", "precedents", str(written), "change", "--json"]
        )
        assert result.exit_code == 0, result.output
        answers.append(json.loads(result.stdout)["reads"])

    behind, ahead = answers
    assert behind == [
        {"source": "a@1", "target": "change@1", "transformations": [_NOW, _at(-1)]}
    ]
    assert ahead == [
        {"source": "a@1", "target": "change@1", "transformations": [_NOW, _at(1)]}
    ]


def test_a_trace_names_both_periods_on_the_arrow(tmp_path: Path) -> None:
    """The shell's label names this period beside the shifted one, never alone."""
    written = tmp_path / "audit.json"
    written.write_text(GraphExporter(_run(_difference_over(_previous))).export())

    said = CliRunner().invoke(
        app, ["audit", "trace", str(written), "change", "--depth", "1"]
    )

    assert said.exit_code == 0, said.output
    assert _needle("a@1 (t; t\u22121)") in _unwrapped(said.stdout)


def test_a_trace_claims_no_period_for_a_window_the_file_does_not_state(
    tmp_path: Path,
) -> None:
    """``cum_sum(a.next_period()) + a.previous_period()`` reads ``a`` ahead.

    The running sum of next period's values reads ``a[1..t+1]``; a window
    shifted inward cannot be written, so the file states the aggregation
    with no periods. Writing ``t`` for it beside the ``t-1`` read would tell
    a reviewer the formula never looks ahead.
    """

    def define(af: ActuarialFrame) -> None:
        af.y = _next(af.a).cum_sum() + _previous(af.a)

    written = tmp_path / "audit.json"
    written.write_text(GraphExporter(_run(define)).export())

    said = CliRunner().invoke(
        app, ["audit", "trace", str(written), "y", "--depth", "1"]
    )

    assert said.exit_code == 0, said.output
    assert _needle("a@1 (t\u22121)") in _unwrapped(said.stdout)


def _a_shift_beside_an_engine_fragment(af: ActuarialFrame) -> None:
    """``a.prev`` beside Polars text reading ``a`` one period ahead."""
    ahead = pl.col("a").list.eval(pl.element().shift(-1, fill_value=0.0))
    af.y = _previous(af.a) + ahead
    af.z = ahead


def test_a_trace_claims_no_period_for_an_engine_fragment_s_read(
    tmp_path: Path,
) -> None:
    """An engine fragment's reads are claimed at ``t`` without being seen there.

    ``a.prev + <Polars reading a[t+1]>`` reads ``a[t-1]`` and ``a[t+1]``; the
    file's no-offset entry for the fragment states no period (section 9), so
    labelling it ``t`` would show a read that is not there and hide the
    look-ahead. The fragment read on its own is labelled nothing either.
    """
    written = tmp_path / "audit.json"
    written.write_text(GraphExporter(_run(_a_shift_beside_an_engine_fragment)).export())

    for column, label in (("y", "a@1 (t\u22121)"), ("z", "z@1  \u2190 a@1")):
        said = CliRunner().invoke(
            app, ["audit", "trace", str(written), column, "--depth", "1"]
        )
        assert said.exit_code == 0, said.output
        assert _unwrapped(said.stdout).endswith(_needle(label)), said.stdout


def test_three_offsets_and_this_period_come_in_one_stable_order() -> None:
    """No offset first, then each distance ascending -- not the formula's order.

    The formula names the reads in a scrambled order on purpose, and a
    second read at a distance already stated adds no entry.
    """

    def define(af: ActuarialFrame) -> None:
        af.mixed = (
            _next(af.a)
            + af.a.projection.at_period(-2, fill_value=0.0)
            - af.a
            + _previous(af.a)
            + _next(af.a)
        )

    artifact = _exported(_run(define))

    assert _reads(artifact, "mixed") == {"a": [_NOW, _at(-2), _at(-1), _at(1)]}


def test_two_shifted_reads_with_no_read_of_this_period_write_no_bare_entry() -> None:
    """A missing offset means this period, so it is written only where one was read."""

    def define(af: ActuarialFrame) -> None:
        af.spread = _next(af.a) - _previous(af.a)

    artifact = _exported(_run(define))

    assert _reads(artifact, "spread") == {"a": [_at(-1), _at(1)]}


# --- what does not move ------------------------------------------------------


def test_a_read_at_one_period_is_written_as_it_was() -> None:
    """One read, or one distance read twice, is still one entry."""

    def define(af: ActuarialFrame) -> None:
        af.lag = _previous(af.a)
        af.twice = af.a * 2.0 + af.a
        af.lag_twice = _previous(af.a) * _previous(af.a)

    artifact = _exported(_run(define))

    assert _reads(artifact, "lag") == {"a": [_at(-1)]}
    assert _reads(artifact, "twice") == {"a": [_NOW]}
    assert _reads(artifact, "lag_twice") == {"a": [_at(-1)]}


def test_a_shifted_read_beside_a_window_keeps_its_offset() -> None:
    """``cum_sum(a) - a.previous_period()`` states the window and the distance.

    The cumulative read is the run up to this period, and the shifted read
    is one period back; the record used to drop the distance because the
    two reads sat at different periods.
    """
    tree = BinOp(
        "sub",
        Call("cum_sum", (Col("a"),), (("reverse", False),)),
        Call("projection.previous_period", (Col("a"), Lit(0.0))),
    )

    assert classify_reads(tree)["a"] == ReadClaim(
        TRANSFORMATION,
        None,
        (
            ReadWay("TRANSFORMATION", None, -1),
            ReadWay("AGGREGATION", Periods("first", 0)),
        ),
    )


def test_the_document_validates_and_no_fingerprint_moves() -> None:
    """The facet is outside the canonical bytes; only the seal sees it."""
    artifact = _exported(_run(_difference_over(_previous)))

    assert validate_artifact(artifact).ok
    assert artifact["graph_fingerprint"] == _GRAPH_FINGERPRINT


# --- the claims, in memory --------------------------------------------------


def test_two_reads_bound_to_one_node_keep_both_periods() -> None:
    """Two references resolved to one node add their periods up, as one walk would."""
    now = ReadClaim(TRANSFORMATION)
    behind = ReadClaim(TRANSFORMATION, -1)

    assert stronger(behind, now) == ReadClaim(
        TRANSFORMATION,
        None,
        (ReadWay("TRANSFORMATION"), ReadWay("TRANSFORMATION", None, -1)),
    )
    assert stronger(behind, behind) == behind
    assert stronger(ReadClaim(AGGREGATION), behind).edge == TRANSFORMATION


# --- the verifier's probe, as it reads now ----------------------------------


def test_the_verifier_s_four_columns() -> None:
    """``res - res.previous_period()`` and its three neighbours, each read stated."""

    def define(af: ActuarialFrame) -> None:
        af.res = af.a * 10.0 + 5.0
        af.chg = af.res - _previous(af.res)
        af.chg2 = af.res * 2.0 - af.res.projection.at_period(-2, fill_value=0.0)
        af.fwd = _next(af.res) - af.res
        af.only_prev = _previous(af.res) * 1.0

    artifact = _exported(_run(define))

    assert _reads(artifact, "chg") == {"res": [_NOW, _at(-1)]}
    assert _reads(artifact, "chg2") == {"res": [_NOW, _at(-2)]}
    assert _reads(artifact, "fwd") == {"res": [_NOW, _at(1)]}
    assert _reads(artifact, "only_prev") == {"res": [_at(-1)]}


def test_section_9_says_an_engine_native_read_states_no_period() -> None:
    """An escape hatch's reads are claimed at this period without being seen there.

    So the rule that an absent offset means this period only carries the
    exception, or a consumer would draw a proof the file does not support.
    """
    from pathlib import Path

    spec = (
        Path(__file__).resolve().parents[4] / "spec/graph-artifact/v0-preview.md"
    ).read_text()
    edges = " ".join(spec.split("## 9. Edges", 1)[1].split("## 10.", 1)[0].split())
    assert "Except where the reading node's periods cannot be seen." in edges
    assert (
        "`engine_native` or `opaque`, an absent `offset` therefore states nothing"
        in edges
    )
