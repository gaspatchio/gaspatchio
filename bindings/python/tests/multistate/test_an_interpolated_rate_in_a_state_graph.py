# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A state graph's rate read between pivots on the periods in a state (11.1.44).

A recovery rate published at durations 0, 6, 12 and 24 months on claim, read
between them on the months-in-state grid, equals the same rate read exactly
off a table spelling out every month's interpolated value: the read is one
value per cell, so section 17's cells carry it.
"""

from __future__ import annotations

import datetime

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, _shape
from gaspatchio.assumptions import Table
from gaspatchio.frame.lowering import artefacts
from gaspatchio.multistate import StateGraph

PIVOTS = [0, 6, 12, 24]
RATES = [0.30, 0.20, 0.10, 0.05]


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


def by_hand(months: int) -> float:
    """Return 11.1.44's rate at a whole number of months, held flat past 24."""
    if months >= PIVOTS[-1]:
        return RATES[-1]
    i = max(j for j in range(len(PIVOTS) - 1) if PIVOTS[j] <= months)
    w = (months - PIVOTS[i]) / (PIVOTS[i + 1] - PIVOTS[i])
    return RATES[i] + w * (RATES[i + 1] - RATES[i])


def _frame() -> ActuarialFrame:
    return ActuarialFrame(
        pl.DataFrame({"policy_id": [1, 2], "q": [0.01, 0.02]})
    ).projection.set(start_date=datetime.date(2025, 1, 31), n_periods=18, frequency="monthly")


def recovery(name: str, interpolated: bool) -> ActuarialFrame:
    """Return a claim model whose recovery rate reads months on claim."""
    if interpolated:
        table = Table(
            name=f"{name}_pivots",
            source=pl.DataFrame({"dur": PIVOTS, "r": RATES}),
            dimensions={"dur": "dur"},
            value="r",
        )
    else:
        table = Table(
            name=f"{name}_every_month",
            source=pl.DataFrame(
                {"dur": list(range(40)), "r": [by_hand(m) for m in range(40)]}
            ),
            dimensions={"dur": "dur"},
            value="r",
        )
    af = _frame()
    g = StateGraph(name, states=["sick", "active", "dead"])
    g.clock("sick")
    on_claim = g.time_in("sick")
    rate = (
        table.lookup(dur=on_claim, interpolate="dur", extrapolate="flat")
        if interpolated
        else table.lookup(dur=on_claim)
    )
    g.probabilities_in_order("sick", [{"dead": af.q}, {"active": rate}])
    af.back = g.occupancy(af, state="active", given="sick", time_in=0)
    return af


def test_the_cells_read_between_pivots_as_an_exact_table_would() -> None:
    between = recovery("interp_rec_a", interpolated=True).collect()["back"]
    exact = recovery("interp_rec_b", interpolated=False).collect()["back"]
    assert between.to_list() == exact.to_list()
