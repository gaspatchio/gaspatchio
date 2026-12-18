# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A fold of many states and streams hands each read its own field, bit for bit.

The kernel answers one struct per policy: the lives in each state, and for
each stream its cash, its value at the start and the reserve held in each
state. A product of 26 states and 48 streams is 1,370 fields. Each read of
the product must come back exactly as it does from a product declaring that
stream alone, on the same moves: the lives move the same way whatever is
paid, and each stream is valued on its own. A field handed to the wrong read
-- a state's lives for its neighbour's, one stream's reserve for another's --
differs, because every state and stream here has its own numbers.
"""

from __future__ import annotations

import datetime

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.frame.lowering.state_graph_fold import unnested
from gaspatchio.multistate import StateGraph

STATES = [f"s{i}" for i in range(24)]
DISCOUNT = 0.03


def _frame(extra: dict[str, list[float]] | None = None) -> ActuarialFrame:
    book = pl.DataFrame(
        {"policy_id": [1, 2, 3], "scale": [1.0, 0.7, 1.3], **(extra or {})}
    )
    return ActuarialFrame(book).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=24, frequency="monthly"
    )


def _moves(g: StateGraph, af: ActuarialFrame) -> None:
    """Each state moves on to the next and out to death, at rates its own."""
    for i, state in enumerate(STATES):
        onward = STATES[i + 1] if i + 1 < len(STATES) else "out"
        g.probability(state, onward, 0.02 + 0.003 * i + 0.0005 * af.month * af.scale)
        g.probability(state, "dead", 0.001 * (i + 1) * af.scale)


def _graph(af: ActuarialFrame, streams: list[str]) -> StateGraph:
    g = StateGraph("wide", states=[*STATES, "out", "dead"])
    _moves(g, af)
    for i, state in enumerate(STATES):
        if f"in_{state}" in streams:
            g.pays(10.0 + i, while_in=state, timing="end_of_period", name=f"in_{state}")
        if f"died_{state}" in streams:
            g.pays(1000.0 + 7 * i, on=(state, "dead"), name=f"died_{state}")
    return g


ALL = [f"{kind}_{state}" for state in STATES for kind in ("in", "died")]


def _reads(g: StateGraph, af: ActuarialFrame, streams: list[str]) -> dict[str, object]:
    reads: dict[str, object] = {}
    for state in STATES:
        reads[f"occ_{state}"] = g.occupancy(af, state=state, given="s0")
    for stream in streams:
        paid_in = stream.split("_", 1)[1]
        reads[f"cf_{stream}"] = g.cashflow(af, stream, given="s0")
        reads[f"v0_{stream}"] = g.reserve(
            af, given="s0", discount=DISCOUNT, payments=[stream]
        )
        reads[f"held_{stream}"] = g.held_reserve(
            af, state=paid_in, given="s0", discount=DISCOUNT, payments=[stream]
        )
    return reads


def _collected(af: ActuarialFrame, reads: dict[str, object]) -> pl.DataFrame:
    for name, read in reads.items():
        setattr(af, name, read)
    return af.collect().select(*reads)


def test_the_fold_is_wide_enough_to_matter() -> None:
    af = _frame()
    g = _graph(af, ALL)
    payments = len(STATES) + len(STATES)
    states = len(g.states)
    fields = states + payments + states * payments + payments
    assert fields == 1370


@pytest.mark.parametrize("engine", ["in-memory", "streaming"])
def test_every_read_of_the_wide_fold_is_its_stream_s_own(engine: str) -> None:
    af = _frame()
    wide = _graph(af, ALL)
    reads = _reads(wide, af, ALL)
    for name, read in reads.items():
        setattr(af, name, read)
    got = af.collect(engine=engine).select(*reads)

    for stream in ALL:
        alone = _frame()
        one = _graph(alone, [stream])
        want = _collected(alone, _reads(one, alone, [stream]))
        for read in (f"cf_{stream}", f"v0_{stream}", f"held_{stream}"):
            assert got[read].to_list() == want[read].to_list(), read
        for state in STATES:
            read = f"occ_{state}"
            assert got[read].to_list() == want[read].to_list(), read


def test_a_column_named_like_a_field_is_read_as_the_model_s() -> None:
    """A rate read from a column the model named ``occ_0`` folds as any other."""
    af = _frame({"occ_0": [0.01, 0.02, 0.03], "held_0_0": [0.5, 0.5, 0.5]})
    g = StateGraph("named", states=["active", "dead"])
    g.probability("active", "dead", af.occ_0 * af.held_0_0)
    g.pays(1.0, while_in="active", timing="beginning_of_period", name="premium")
    af.lives = g.occupancy(af, state="active", given="active")
    af.value = g.reserve(af, given="active", discount=DISCOUNT)
    frame = af.collect()
    for rate, lives in zip([0.005, 0.01, 0.015], frame["lives"].to_list(), strict=True):
        assert lives[:3] == pytest.approx([1.0, 1 - rate, (1 - rate) ** 2])
    assert frame.columns[:4] == ["policy_id", "scale", "occ_0", "held_0_0"]


def _answer(fields: list[str]) -> pl.DataFrame:
    return pl.DataFrame({"key": [1, 2]}).with_columns(
        pl.struct(
            [pl.lit([float(i)] * 3).alias(name) for i, name in enumerate(fields)]
        ).alias("answer")
    )


LAYOUT = ["occ_0", "occ_1", "cf_0", "held_0_0", "held_1_0", "v0_0"]
HIDDEN = [f"__state_graph_x_{name}" for name in LAYOUT]


def test_each_field_becomes_its_own_hidden_column() -> None:
    frame = unnested(
        _answer(LAYOUT), grouping=["key"], column="answer", fields=LAYOUT, names=HIDDEN
    )
    assert frame.columns == ["key", *HIDDEN]
    for i, name in enumerate(HIDDEN):
        assert frame[name].to_list() == [[float(i)] * 3] * 2


@pytest.mark.parametrize(
    ("held", "names"),
    [
        pytest.param([*LAYOUT[:2], *LAYOUT[3:]], HIDDEN, id="a field missing"),
        pytest.param(
            [LAYOUT[0], LAYOUT[2], LAYOUT[1], *LAYOUT[3:]], HIDDEN, id="two swapped"
        ),
        pytest.param([*LAYOUT, "v0_1"], HIDDEN, id="a field more"),
        pytest.param(LAYOUT, HIDDEN[:-1], id="a name short"),
    ],
)
def test_a_struct_not_as_laid_out_is_refused(held: list[str], names: list[str]) -> None:
    """The rename goes by position, so a struct out of its layout is never renamed."""
    with pytest.raises(RuntimeError, match="internal invariant violation"):
        unnested(
            _answer(held), grouping=["key"], column="answer", fields=LAYOUT, names=names
        )
