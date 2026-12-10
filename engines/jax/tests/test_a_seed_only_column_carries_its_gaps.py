# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A seed column only a start per policy reads carries its gaps to where it is read.

A read starting each policy where its own status says seeds only the policies
starting in a clocked state, so a seed column may be empty on the rest
(section 17.1). This engine carried a number's gap as a NaN and refused it
where read, but:

- a text seed's gap was read as a value, so a claim with no code was valued
  where Polars refuses it;
- a date seed's gap was refused from the book, so a book Polars values was
  refused outright.

A text gap is now the absent code and a date gap the absent day, each refused
by name on a policy whose own start reads it, and nowhere else.
"""

from __future__ import annotations

import datetime

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when
from gaspatchio.engines.report import EngineRefusal
from gaspatchio.multistate import StateGraph

_STARTS = ["healthy", "sick", "dead"]
_BOOK = pl.DataFrame(
    {
        "policy_id": [f"P{k}" for k in range(6)],
        "start": ["healthy", "sick", "dead", "healthy", "sick", "healthy"],
        "months": [2, 3, 1, 0, 14, 5],
        "code": ["std", "enhanced", "std", "std", "std", "std"],
        "onset": [datetime.date(2024, 3, 1)] * 6,
        "i": [0.010 + 0.001 * k for k in range(6)],
        "q": [0.002 + 0.0003 * k for k in range(6)],
        "r": [0.050 - 0.002 * k for k in range(6)],
        "m": [0.004 + 0.0005 * k for k in range(6)],
    }
)


def _frame(**seed: list[object]) -> ActuarialFrame:
    return ActuarialFrame(
        _BOOK.with_columns(**{k: pl.Series(v) for k, v in seed.items()})
    ).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=24, frequency="monthly"
    )


def _graph(
    af: ActuarialFrame, *, entry: object, name: str, recovered: object
) -> StateGraph:
    g = StateGraph("seeds", states=["healthy", "sick", "dead"])
    g.clock("sick")
    at_entry = g.at_entry("sick", entry, name=name)
    g.probability("healthy", "sick", af.i)
    g.probability("healthy", "dead", af.q)
    g.probability(
        "sick", "healthy", when(recovered(at_entry)).then(af.r * 0.5).otherwise(af.r)
    )  # type: ignore[operator]
    g.probability("sick", "dead", af.m)
    return g


def test_a_text_seed_missing_where_its_start_reads_it_is_refused() -> None:
    """P4 starts in 'sick' with no claim code: refused, as Polars refuses it."""
    af = _frame(claim_code=[None, "enhanced", None, None, None, None])
    g = _graph(
        af, entry=af.code, name="code_at_claim", recovered=lambda c: c == "enhanced"
    )
    af.lives = g.occupancy(
        af,
        state="sick",
        given=af["start"],
        starts=_STARTS,
        time_in=af.months,
        entry={"code_at_claim": af.claim_code},
    )

    with pytest.raises(EngineRefusal) as refused:
        af.collect(engine="jax")
    said = str(refused.value)
    assert "entry= 'code_at_claim' of the policies starting in 'sick' · 1 ·" in said, (
        said
    )


def test_a_date_seed_missing_where_no_start_reads_it_is_valued_as_polars_does() -> None:
    """The date is there for each policy starting in 'sick', and nowhere else."""
    onsets = [
        None,
        datetime.date(2024, 6, 1),
        None,
        None,
        datetime.date(2023, 1, 1),
        None,
    ]
    af = _frame(claim_start=onsets)
    g = _graph(
        af,
        entry=af.onset,
        name="claim_date",
        recovered=lambda d: d >= datetime.date(2024, 1, 1),
    )
    af.lives = g.occupancy(
        af,
        state="sick",
        given=af["start"],
        starts=_STARTS,
        time_in=af.months,
        entry={"claim_date": af.claim_start},
    )

    assert (
        af.collect(engine="jax")["lives"].to_list() == af.collect()["lives"].to_list()
    )
