# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""What a state graph's refusals say, in the words of the line the model wrote.

A product is valued through four doors -- the lives in a state, a stream's
cash, the reserve held in a state and a stream's value at the start -- and a
refusal of any read names the door that wrote it, never the occupancy door
for all four. A product cannot read its own lives in its own rates, and is
told so plainly. A first read that is itself the move is named once. A lookup
key read off the clock is a flag where it compares the clock or carries a flag
fixed on entry, and is read as the flag rule reads one on the frame. And the
fold's refusal tracer says each refusal of a kind as one kind, quotes a long
list by its ends, and wraps only a refusal, never a fault in its own code.
"""

from __future__ import annotations

import datetime
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, _shape, when
from gaspatchio._semantic.ir import BinOp, Call, Col
from gaspatchio.assumptions import Table
from gaspatchio.errors import ValidationError
from gaspatchio.frame.base import _state_graph_read_said
from gaspatchio.frame.lowering import artefacts
from gaspatchio.frame.lowering.cell_domain import refuse_unless_a_rate
from gaspatchio.frame.lowering.kinds import a_number_refused, refuse_unless_a_number
from gaspatchio.frame.lowering.rules.state_graph import _declared, _text, _written_by
from gaspatchio.frame.lowering.state_graph_fold import stream_expr
from gaspatchio.frame.lowering.state_graph_refusal import (
    _LOOKUP_MISS,
    _MISSED_KEYS,
    _kind,
    _shown,
    said_of,
)
from gaspatchio.frame.lowering.state_graph_spec import DOOR_CALLS, STATE_GRAPH_DOORS
from gaspatchio.multistate import StateGraph
from gaspatchio.multistate._fold import fold
from gaspatchio.multistate.graph import _refuse_the_lives_of

if TYPE_CHECKING:
    from collections.abc import Callable

    from gaspatchio.column import ExpressionProxy

START = datetime.date(2025, 1, 31)
# Dyadic rates, so every hand figure below is exact in binary.
BOOK = pl.DataFrame(
    {
        "policy_id": [1, 2],
        "inception": [0.125, 0.0625],
        "death": [0.0625, 0.03125],
        "months_on_claim": [1, 0],
        "smoker": [True, False],
    }
)


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


def _projected() -> ActuarialFrame:
    return ActuarialFrame(BOOK).projection.set(
        start_date=START, n_periods=3, frequency="monthly"
    )


def _product(af: ActuarialFrame, name: str = "ip") -> StateGraph:
    g = StateGraph(name, states=["active", "disabled", "dead"])
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    return g


# --- the doors' names -------------------------------------------------------------


def test_each_door_is_named_by_the_call_it_writes() -> None:
    assert dict(STATE_GRAPH_DOORS) == {
        "state_graph.occupancy": "occupancy",
        "state_graph.cashflow": "cashflow",
        "state_graph.held": "held_reserve",
        "state_graph.value0": "reserve",
        "state_graph.movements": "movements",
    }
    assert set(DOOR_CALLS) == set(STATE_GRAPH_DOORS.values())
    for door, call in DOOR_CALLS.items():
        assert call.startswith(f"g.{door}(af, "), call


@pytest.mark.parametrize(("identifier", "door"), sorted(STATE_GRAPH_DOORS.items()))
def test_the_rule_names_the_door_that_writes_each_call(
    identifier: str, door: str
) -> None:
    assert _written_by(Call(identifier, (), ())) == (f"g.{door}", DOOR_CALLS[door])


@pytest.mark.parametrize(("identifier", "door"), sorted(STATE_GRAPH_DOORS.items()))
def test_a_record_naming_a_state_the_product_lacks_is_refused_in_its_door_s_name(
    identifier: str, door: str
) -> None:
    """A call edited by hand reaches the lowering, which names the door to use."""
    af = _projected()
    written = _product(af).occupancy(af, state="disabled")._node  # noqa: SLF001
    assert isinstance(written, Call)
    edited = Call(
        identifier,
        written.args,
        tuple((k, "retired" if k == "given" else v) for k, v in written.attrs),
    )
    attrs = dict(edited.attrs)
    product = artefacts.state_graph_for(
        str(attrs["fingerprint"]), str(attrs["schedule"]), str(attrs["bases"])
    )

    with pytest.raises(ValueError, match=r"given='retired'") as refused:
        _declared(edited, "given", product)

    message = str(refused.value)
    assert f"not written by g.{door} for this product" in message, message
    assert f"value it with {DOOR_CALLS[door]} naming one of them" in message, message
    assert "'active', 'disabled', 'dead'" in message
    assert "__" not in message


@pytest.mark.parametrize(("identifier", "door"), sorted(STATE_GRAPH_DOORS.items()))
def test_a_record_missing_a_member_is_refused_in_its_door_s_name(
    identifier: str, door: str
) -> None:
    edited = Call(identifier, (), (("fingerprint", None),))
    with pytest.raises(ValueError, match=r"carries fingerprint=None") as refused:
        _text(edited, "fingerprint")
    message = str(refused.value)
    assert f"The record was not written by g.{door};" in message, message
    assert f"value the product with {DOOR_CALLS[door]}" in message, message


def test_a_read_after_a_break_is_noted_in_the_doors_the_line_wrote() -> None:
    """The note names each door the line read the product through, once."""
    run = ("sha256:f", "sha256:s", "sha256:b")
    filed = (("fingerprint", run[0]), ("schedule", run[1]), ("bases", run[2]))
    held = Call(
        "state_graph.held", (), (*filed, ("state", "disabled"), ("payment", "benefit"))
    )
    lives = Call("state_graph.occupancy", (), (*filed, ("state", "active")))
    elsewhere = Call(
        "state_graph.value0",
        (),
        (("fingerprint", "sha256:g"), ("schedule", run[1]), ("bases", run[2])),
    )

    assert (
        _state_graph_read_said(BinOp("sub", held, held), run, "ip")
        == "The read of g.held_reserve(...) on StateGraph 'ip'"
    )
    assert (
        _state_graph_read_said(BinOp("add", lives, held), run, "ip")
        == "The read of g.occupancy(...) and g.held_reserve(...) on StateGraph 'ip'"
    )
    assert (
        _state_graph_read_said(elsewhere, run, "ip")
        == "The read of StateGraph 'ip' on this line"
    )
    assert _state_graph_read_said(None, run, "ip") == (
        "The read of StateGraph 'ip' on this line"
    )


@pytest.mark.parametrize("door", sorted(DOOR_CALLS))
def test_a_column_passed_where_the_frame_goes_names_the_door_called(door: str) -> None:
    af = _projected()
    with pytest.raises(ValidationError, match="af= was given a column") as refused:
        _product(af)._require_frame(af.inception, door=door)  # noqa: SLF001
    message = str(refused.value)
    assert (
        "Pass the frame itself, the one whose columns the product's rates read: "
        f"{DOOR_CALLS[door]}"
    ) in message, message


def test_a_read_from_another_process_names_every_door_that_values_a_product() -> None:
    with pytest.raises(KeyError) as unfiled:
        artefacts.state_graph_for("sha256:a", "sha256:b", "sha256:c")
    with pytest.raises(KeyError) as unlaid:
        artefacts.state_graph_fold_for("__state_graph_laid_nowhere")
    for refused in (unfiled, unlaid):
        message = str(refused.value)
        doors = "g.occupancy, g.cashflow, g.held_reserve, g.reserve or g.movements"
        assert doors in message, (
            message
        )


# --- a product's own lives, another product's reserve ------------------------------


def test_a_product_reading_its_own_lives_is_refused_without_a_column_move() -> None:
    """The fold of a product cannot read the fold's own answer.

    A column assigned from the lives holds the product as declared before the
    line reading it, so the column move would value another product: the
    refusal offers none.
    """
    af = _projected()
    g = StateGraph("own", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", af.inception)
    lives = g.occupancy(af, state="disabled")

    with pytest.raises(ValidationError) as refused:
        g.probability("disabled", "dead", lives * 0.1)

    message = str(refused.value)
    assert message.startswith(
        "the rate on the edge 'disabled' -> 'dead' reads the lives of "
        "StateGraph 'own', the product it is declared on."
    ), message
    assert "assign them to a column" not in message, message
    assert "another product" in message, message
    assert (
        "Write the rate on the edge 'disabled' -> 'dead' from columns of the frame"
        in message
    )
    assert "__" not in message, message


def test_another_product_s_lives_keep_the_column_move() -> None:
    af = _projected()
    lives = _product(af, name="first").occupancy(af, state="disabled")
    g = StateGraph("second", states=["in", "out"])

    with pytest.raises(ValidationError) as refused:
        g.probability("in", "out", lives * 0.5)

    assert str(refused.value).startswith(
        "the rate on the edge 'in' -> 'out' reads the lives StateGraph 'first' "
        "values; assign them to a column first -- af.first_disabled = the same "
        ".occupancy(af, state='disabled', ...) read as written here"
    ), refused.value


def test_another_product_s_reserve_read_inline_names_its_door_and_stream() -> None:
    af = _projected()
    lives = _product(af, name="first").occupancy(af, state="disabled")._node  # noqa: SLF001
    assert isinstance(lives, Call)
    held = Call("state_graph.held", lives.args, (*lives.attrs, ("payment", "benefit")))
    attrs = dict(held.attrs)
    run = (str(attrs["fingerprint"]), str(attrs["schedule"]), str(attrs["bases"]))

    with pytest.raises(ValidationError) as refused:
        _refuse_the_lives_of(run, held, "the rate on the edge 'in' -> 'out'", own=False)

    message = str(refused.value)
    assert message.startswith(
        "the rate on the edge 'in' -> 'out' reads the reserve held in 'disabled' "
        "for 'benefit' of StateGraph 'first'; assign it to a column first -- "
        "af.first_benefit = the same .held_reserve(af, ...) read as written here"
    ), message
    assert ".occupancy(" not in message, message


# --- one line named once -------------------------------------------------------------


def test_a_first_read_that_writes_a_product_input_is_named_once() -> None:
    """The line reading the product's lives also writes its death rate.

    The product is bound to the death rate as it stood before that line, so a
    later valuation is refused; the refusal names that line once, and its move
    keeps the product's input as the product reads it.
    """
    af = _projected()
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability(
        "disabled",
        "dead",
        when(on_claim < 1).then(af.death * 4).otherwise(af.death * 2),
    )
    af.death = af.death * 2.0 + g.occupancy(af, state="active") * 0.0
    line = sys._getframe().f_lineno - 1  # noqa: SLF001 -- the line above

    with pytest.raises(
        ValueError, match="by the line that first valued the product"
    ) as refused:
        af.open_claims = g.occupancy(
            af, state="disabled", given="disabled", time_in=af.months_on_claim
        )

    message = str(refused.value)
    assert message.count(f"{Path(__file__).name}:{line}") == 1, message
    assert "after the frame first valued the product" not in message, message
    assert "Write that line's answer under a name of its own" in message, message
    assert "which is another product" in message, message


def test_a_first_read_that_writes_a_seed_says_nothing_of_the_product_reading_it() -> (
    None
):
    """The line valuing a claim also writes its seed, which no rate reads.

    The fold holds while it stays on the plan. Laid again, it is refused over
    that line, named once, and the refusal does not say the product reads a
    column only the valuation does.
    """
    af = _projected()
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", af.inception)
    g.probability("disabled", "dead", 0.25)
    dead = g.occupancy(af, state="dead", given="disabled", time_in=af.months_on_claim)
    five = when(dead.list.max() >= 0.0).then(5).otherwise(5)
    af.months_on_claim = af.months_on_claim + five
    line = sys._getframe().f_lineno - 1  # noqa: SLF001 -- the line above
    af = af.materialize()

    with pytest.raises(
        ValueError, match="by the line that first valued the product"
    ) as refused:
        af.open_claims = g.occupancy(
            af, state="dead", given="disabled", time_in=af.months_on_claim
        )

    message = str(refused.value)
    assert message.count(f"{Path(__file__).name}:{line}") == 1, message
    assert "A frame folds each valuation of a product once" in message, message
    assert "the product reads" not in message, message
    assert "stays as it stood at that first read" in message, message
    assert "pass that column as time_in=" in message, message


def test_with_no_source_spans_a_filter_and_the_next_line_are_two_lines(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two records with no source are not one line, so neither is named as it."""
    monkeypatch.setenv("GASPATCHIO_SOURCE_SPANS", "off")
    af = _projected()
    g = _product(af)
    af = af.filter(g.occupancy(af, state="active").list.get(1) > 0.0)
    af.death = af.death * 2.0

    with pytest.raises(ValueError, match="input 'death' was written again") as refused:
        af.later = g.occupancy(af, state="disabled")

    message = str(refused.value)
    assert "after the frame first valued the product" in message, message
    assert "by the line that first valued the product" not in message, message


def test_a_first_read_that_writes_a_discount_is_named_once() -> None:
    """The line valuing a reserve also writes the rate it is discounted at.

    A discount holds nothing a fold laid over it could answer again: the next
    line reads as if it discounts at the later rate. So the refusal fires on
    that next read with the fold still on the plan, names the line once, and
    says nothing of the product reading a column only the valuation does.
    """
    af = _projected().with_columns(pl.lit(0.04).alias("val_rate"))
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", af.inception)
    g.probability("disabled", "dead", 0.25)
    g.pays(1.0, while_in="disabled", timing="end_of_period", name="benefit")
    held = g.held_reserve(af, state="disabled", discount=af.val_rate)
    five = when(held.list.max() >= 0.0).then(0.01).otherwise(0.01)
    af.val_rate = af.val_rate + five
    line = sys._getframe().f_lineno - 1  # noqa: SLF001 -- the line above

    with pytest.raises(
        ValueError, match="by the line that first valued the product"
    ) as refused:
        af.dlr = g.held_reserve(af, state="disabled", discount=af.val_rate)

    message = str(refused.value)
    assert message.count(f"{Path(__file__).name}:{line}") == 1, message
    assert "A frame folds each valuation of a product once" in message, message
    assert "the product reads" not in message, message
    assert "stays as it stood at that first read" in message, message
    assert "pass that column as discount=" in message, message


# --- a lookup keyed on the clock ------------------------------------------------------

# A claim ends at 25% a month in its first month and 50% after, keyed by a flag
# on the clock. Lives fall ill at the policy's inception rate and stay active
# otherwise. Policy 1 (inception 0.125): t=1, 0.125 at count 0; t=2, 0.03125
# have died and 0.09375 reach count 1, 0.109375 fall ill; t=3, 0.046875 and
# 0.02734375 more die. Policy 2 (0.0625) likewise.
ON_CLAIM_DEAD = [
    [0.0, 0.0, 0.03125, 0.10546875],
    [0.0, 0.0, 0.015625, 0.0537109375],
]
# The same claim ending at 50% a month for a smoker at claim and 25% otherwise,
# keyed by the flag fixed on entry. Policy 1 is a smoker; policy 2 is not.
SMOKER_DEAD = [
    [0.0, 0.0, 0.0625, 0.1484375],
    [0.0, 0.0, 0.015625, 0.0419921875],
]
FLAG_TABLES = {
    "keys 0 and 1": ([0, 1], [0.25, 0.5]),
    "keys 0.0 and 1.0": ([0.0, 1.0], [0.25, 0.5]),
    "keys true and false": ([True, False], [0.5, 0.25]),
}


def _keyed(
    af: ActuarialFrame, name: str, keys: list[object], values: list[float]
) -> Table:
    return Table(
        name=name,
        source=pl.DataFrame({"w": keys, "q": values}),
        dimensions={"w": "w"},
        value="q",
    )


def _claims_keyed_by(
    af: ActuarialFrame, name: str, table: Table, key: str
) -> StateGraph:
    g = StateGraph(name, states=["active", "disabled", "dead"])
    g.clock("disabled")
    if key == "on the clock":
        flag = g.time_in("disabled") >= 1
    else:
        flag = g.at_entry("disabled", af.smoker, name="smoker_at_claim")
    g.probability("active", "disabled", af.inception)
    g.probability("disabled", "dead", table.lookup(w=flag))
    return g


@pytest.mark.parametrize("held", sorted(FLAG_TABLES))
@pytest.mark.parametrize(
    ("key", "want"),
    [("on the clock", ON_CLAIM_DEAD), ("fixed at entry", SMOKER_DEAD)],
)
def test_a_flag_key_on_the_cells_reads_as_the_frame_reads_one(
    held: str, key: str, want: list[list[float]]
) -> None:
    """A comparison of the clock, or a flag fixed on entry, is read as 0 or 1."""
    af = _projected()
    keys, values = FLAG_TABLES[held]
    name = f"flag_{len(key)}_{len(held)}"
    af.dead = _claims_keyed_by(af, name, _keyed(af, name, keys, values), key).occupancy(
        af, state="dead"
    )
    got = af.collect()["dead"].to_list()
    for row, expected in zip(got, want, strict=True):
        assert row == pytest.approx(expected, abs=1e-15)


@pytest.mark.parametrize(
    ("key", "said", "move"),
    [
        (
            "on the clock",
            "g.time_in('disabled') >= 1 is true or false",
            "look the table up by when(g.time_in('disabled') >= 1).then(2).otherwise(1)",
        ),
        (
            "fixed at entry",
            "the value at entry 'smoker_at_claim' is true or false",
            "a when() on the value at entry 'smoker_at_claim'",
        ),
    ],
)
def test_a_flag_key_on_the_cells_against_codes_is_refused_by_name(
    key: str, said: str, move: str
) -> None:
    af = _projected()
    name = f"codes_{len(key)}"
    g = _claims_keyed_by(af, name, _keyed(af, name, [1, 2], [0.25, 0.5]), key)

    with pytest.raises((TypeError, ValueError, pl.exceptions.PolarsError)) as refused:
        af.dead = g.occupancy(af, state="dead")
        af.collect()

    message = str(refused.value)
    assert not isinstance(refused.value, pl.exceptions.SchemaError), message
    assert f"cannot be looked up on dimension 'w' with a flag: {said}" in message, (
        message
    )
    assert "this table's keys are 1, 2" in message, message
    assert move in message, message
    assert "extend the table" not in message, message
    assert "__state_graph" not in message, message


def test_a_flag_key_on_the_cells_against_text_keys_is_refused_by_name() -> None:
    af = _projected()
    g = _claims_keyed_by(
        af,
        "text_keys",
        _keyed(af, "text_keys", ["N", "Y"], [0.25, 0.5]),
        "on the clock",
    )

    with pytest.raises((TypeError, ValueError, pl.exceptions.PolarsError)) as refused:
        af.dead = g.occupancy(af, state="dead")
        af.collect()

    message = str(refused.value)
    assert "holds the dimension's keys as text" in message, message
    assert "__state_graph" not in message, message


@pytest.mark.parametrize(
    ("said", "key", "keys"),
    [
        ("a comparison", lambda on_claim: on_claim >= 1, [1]),
        ("a comparison times a number", lambda on_claim: (on_claim >= 1) * 2, [2]),
    ],
)
def test_a_flag_key_that_misses_on_the_cells_is_named_by_its_dimension(
    said: str, key: Callable[[ExpressionProxy], ExpressionProxy], keys: list[int]
) -> None:
    """A table holding one side of the flag misses the other, by the model's name."""
    af = _projected()
    name = f"one_sided_{len(said)}"
    g = StateGraph(name, states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", af.inception)
    table = _keyed(af, name, list(keys), [0.25])
    g.probability("disabled", "dead", table.lookup(w=key(g.time_in("disabled"))))

    with pytest.raises(pl.exceptions.ComputeError, match="has missing keys") as refused:
        af.dead = g.occupancy(af, state="dead")
        af.collect()

    message = str(refused.value)
    assert "answer_as_written" not in message, message
    assert "for key column 'w'" in message, message
    assert "(w=0.0)" in message, message


def test_a_flag_key_that_misses_on_the_cells_keeps_the_table_s_miss_rule() -> None:
    """One side of the flag and on_missing is a basis: what the rule says stands."""
    af = _projected()
    g = StateGraph("one_sided_fill", states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", af.inception)
    table = _keyed(af, "one_sided_fill", [1], [0.25])
    g.probability(
        "disabled",
        "dead",
        table.lookup(w=g.time_in("disabled") >= 1, on_missing=0.5),
    )

    af.dead = g.occupancy(af, state="dead")

    # Read as the claim table above with its two rates swapped: 0.5 in the
    # first month on claim, 0.25 after. Policy 1: 0.0625 die at t=2; 0.0625
    # reach count 1 and 0.109375 fall ill; t=3 adds 0.015625 and 0.0546875.
    assert af.collect()["dead"].to_list()[0] == pytest.approx(
        [0.0, 0.0, 0.0625, 0.1328125], abs=1e-15
    )


# The ways a tree reaches the cells besides a rate out of a life entering an
# uncapped clock.
FLAG_ROUTES = ("a payment pattern", "a seeded claim", "a pooled clock", "an intensity")


def _flag_on(af: ActuarialFrame, g: StateGraph, key: str) -> ExpressionProxy:
    if key == "on the clock":
        return g.time_in("disabled") >= 1
    return g.at_entry("disabled", af.smoker, name="smoker_at_claim")


def _flag_product(
    af: ActuarialFrame,
    name: str,
    key: str,
    route: str,
    read: Callable[[ExpressionProxy], ExpressionProxy],
) -> StateGraph:
    """Declare one route with the flag ``key``, its value read by ``read``."""
    g = StateGraph(name, states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=1 if route == "a pooled clock" else None)
    g.probability("active", "disabled", af.inception)
    value = read(_flag_on(af, g, key))
    if route == "a payment pattern":
        g.probability("disabled", "dead", 0.25)
        g.pays(
            1.0,
            while_in="disabled",
            timing="beginning_of_period",
            name="benefit",
            pattern=value,
        )
    elif route == "an intensity":
        g.intensity("disabled", "dead", value)
    else:
        g.probability("disabled", "dead", value)
    return g


def _flag_answer(
    af: ActuarialFrame, g: StateGraph, key: str, route: str
) -> list[list[float]]:
    """Return the route's answer per policy: a stream's cash, or the lives dead."""
    if route == "a payment pattern":
        folded = fold(af, g)
        cash = stream_expr(folded.spec, "cashflow", "benefit").alias("cash")
        return folded.plan.select(cash).collect()["cash"].to_list()
    seeds: dict[str, object] = {}
    if route == "a seeded claim":
        seeds = {"given": "disabled", "time_in": af.months_on_claim}
        if key == "fixed at entry":
            seeds["entry"] = {"smoker_at_claim": af.smoker}
    af.dead = g.occupancy(af, state="dead", **seeds)
    return af.collect()["dead"].to_list()


@pytest.mark.parametrize("held", sorted(FLAG_TABLES))
@pytest.mark.parametrize("key", ["on the clock", "fixed at entry"])
@pytest.mark.parametrize("route", FLAG_ROUTES)
def test_a_flag_key_on_every_route_to_the_cells_is_the_frame_s_lookup(
    route: str, key: str, held: str
) -> None:
    """A key read on the cells answers what the frame's lookup answers for that flag.

    The frame reads the same table by a flag column for each side, and a
    second product chooses between those two values with when(): the keyed
    product must value the same, cell by cell. The rate the true side reads
    is held apart from the false side's, so the answer shows which was read.
    """
    keys, values = FLAG_TABLES[held]
    name = f"route_{FLAG_ROUTES.index(route)}_{len(key)}_{len(held)}"
    table = _keyed(_projected(), name, keys, values)

    af = _projected()
    keyed = _flag_product(
        af, f"{name}_keyed", key, route, lambda flag: table.lookup(w=flag)
    )
    got = _flag_answer(af, keyed, key, route)

    framed = _projected()
    framed.always = framed.inception >= 0.0
    framed.never = framed.inception < 0.0
    framed.when_true = table.lookup(w=framed.always)
    framed.when_false = table.lookup(w=framed.never)
    chosen = _flag_product(
        framed,
        f"{name}_chosen",
        key,
        route,
        lambda flag: when(flag).then(framed.when_true).otherwise(framed.when_false),
    )
    want = _flag_answer(framed, chosen, key, route)

    flat = _projected()
    flat.when_false = table.lookup(w=flat.inception < 0.0)
    plain = _flag_product(flat, f"{name}_plain", key, route, lambda _: flat.when_false)
    not_read = _flag_answer(flat, plain, key, route)

    for row, expected in zip(got, want, strict=True):
        assert row == pytest.approx(expected, abs=1e-15)
    assert not_read != want, (route, key)


def test_the_fold_finds_a_missed_lookup_s_keys_in_the_engine_s_own_words() -> None:
    """The pattern reads the extension's refusal as it is written, in any case."""
    af = ActuarialFrame(pl.DataFrame({"age": [40, 99]}))
    table = Table(
        name="miss_words",
        source=pl.DataFrame({"age": [40, 41], "q": [0.25, 0.5]}),
        dimensions={"age": "age"},
        value="q",
    )
    af.q = table.lookup(age=af.age)
    with pytest.raises(pl.exceptions.PolarsError) as refused:
        af.collect()
    said = str(refused.value)

    for written in (said, said.lower(), said.upper()):
        found = _MISSED_KEYS.search(written)
        assert found is not None, written
        assert "99" in found.group("keys"), written
    assert (
        _LOOKUP_MISS.match("lookup on table 'miss_words' has missing keys") is not None
    )


# --- the tracer's voice --------------------------------------------------------------


def test_two_refusals_differing_in_a_numbered_name_are_two_kinds() -> None:
    """Numbers a refusal quotes vary by batch; a number inside a name does not."""

    def kind(said: str) -> tuple[type, str]:
        return _kind(pl.exceptions.ComputeError(said))

    assert kind("Lookup on table 'q1' has missing keys at t=3") != kind(
        "Lookup on table 'q2' has missing keys at t=3"
    )
    assert kind("Lookup on table 'q1' has missing keys at t=3") == kind(
        "Lookup on table 'q1' has missing keys at t=15"
    )
    assert kind("'a' -> 'b' at t=0 is 1.5, outside [0, 1]") == kind(
        "'a' -> 'b' at t=7 is -0.25, outside [0, 1]"
    )


def test_a_refusal_raised_while_a_rate_is_lowered_is_said_of_the_rate() -> None:
    with pytest.raises(TypeError) as refused, said_of("the rate on 'a' -> 'b'"):
        refuse_unless_a_number(line="the call", operand=Col("code"), dtype=pl.String())
    assert str(refused.value).startswith("the rate on 'a' -> 'b': the call: ")


def test_a_fault_in_code_is_not_said_of_a_rate() -> None:
    """An error no refusal raised keeps its own words and its traceback."""

    def fault() -> int:
        return len(3)  # type: ignore[arg-type]

    with pytest.raises(TypeError) as raised, said_of("the rate on 'a' -> 'b'"):
        fault()
    assert "has no len()" in str(raised.value)
    assert not str(raised.value).startswith("the rate on"), raised.value


def test_a_rate_s_refusal_opens_as_a_number_s_does_and_names_its_unit() -> None:
    line = "the rate on 'a' -> 'b'"
    with pytest.raises(TypeError) as refused:
        refuse_unless_a_rate(line=line, operand=Col("issued"), dtype=pl.Date())
    message = str(refused.value)
    assert message.startswith(
        a_number_refused(line=line, operand=Col("issued"), dtype=pl.Date())
    ), message
    assert (
        "af.issued_years, the whole years between another date and af.issued" in message
    )


def test_a_long_list_a_refusal_quotes_is_shown_by_its_ends_and_its_length() -> None:
    assert _shown(list(range(40))) == "[0, 1, ..., 39] (40 values)"
    assert _shown([0.5, 0.25, 0.125]) == "[0.5, 0.25, 0.125]"
    assert _shown("A") == "'A'"
    assert _shown(None) == "null"
