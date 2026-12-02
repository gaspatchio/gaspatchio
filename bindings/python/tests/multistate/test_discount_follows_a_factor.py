# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The discount door follows a Curve's factor through a column's own line.

A factor read as an annual rate discounts by another number altogether, so the
door refuses it by name: at the bare column, under any name the frame made it,
and through the closed list of steps that leave its value as it was. It reads
each column at the definition live at that column's own line, so an alias
keeps meaning what it meant when it was written.

Every hand value below is the verifier's product written out in plain
arithmetic: two states, 2% a month, 1000 paid on the move at month end, twelve
months, an annual effective rate i.
"""

from __future__ import annotations

import datetime
import json
from collections.abc import Callable

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when
from gaspatchio.curves import Curve
from gaspatchio.errors import ValidationError
from gaspatchio.multistate import StateGraph

CURVE_4PCT = Curve.from_zero_rates(tenors=[1.0, 5.0], rates=[0.04, 0.04])

# The hand values: no gaspatchio in either.
DF2 = 1.04**-2.0  # 0.9245562130177514, the two-year factor at a flat 4%
VALUE_AT_4PCT = sum(
    0.98**t * 0.02 * 1000.0 * 1.04 ** (-(t + 1) / 12) for t in range(12)
)  # 210.937..., the reserve at 4%
VALUE_AT_DF2 = sum(
    0.98**t * 0.02 * 1000.0 * (1.0 + DF2) ** (-(t + 1) / 12) for t in range(12)
)  # 155.707..., the same reserve read at the factor as a 92% rate

BOOK = pl.DataFrame(
    {"policy_id": [1], "q": [0.02], "sa": [1000.0], "ten": [2.0], "term": [12]}
)

Door = Callable[[StateGraph, ActuarialFrame, object], object]


def frame() -> ActuarialFrame:
    """Return the one-policy frame, projected twelve months."""
    return ActuarialFrame(BOOK).projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value="term",
        frequency="monthly",
    )


def product(af: ActuarialFrame) -> StateGraph:
    """Return the two-state product over ``af``'s columns."""
    g = StateGraph("vdf", states=["a", "x"])
    g.probability("a", "x", af.q)
    g.pays(af.sa, on=("a", "x"), name="death")
    return g


def _reserve(g: StateGraph, af: ActuarialFrame, discount: object) -> object:
    return g.reserve(af, given="a", discount=discount)


def _held(g: StateGraph, af: ActuarialFrame, discount: object) -> object:
    return g.held_reserve(af, state="a", given="a", discount=discount)


DOORS: list[tuple[str, Door]] = [("reserve", _reserve), ("held", _held)]
DOOR_IDS = [name for name, _ in DOORS]


def _value(af: ActuarialFrame) -> float:
    """Return the value at the start of the projection, on either door."""
    got = af.collect()["v"].to_list()[0]
    return got[0] if isinstance(got, list) else got


# ---- The routes the door refuses, on each door ----


def _alias_one_hop(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.al = af.df
    return af.al


def _alias_two_hops(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.a1 = af.df
    af.a2 = af.a1
    return af.a2


def _alias_three_hops(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.a1 = af.df
    af.a2 = af.a1
    af.a3 = af.a2
    return af.a3


def _alias_after_materialize(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af = af.materialize()
    af.al = af.df
    return af.al


def _alias_across_materialize(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.al = af.df
    af = af.materialize()
    af.a2 = af.al
    return af.a2


def _a_source_since_overwritten(af: ActuarialFrame) -> object:
    """Read at the alias's own line, af.df is the factor (the reverse order)."""
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.v = af.df
    af.df = 0.04
    return af.v


def _stored_round(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.ro = af.df.round(6)
    return af.ro


def _stored_to_float(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.fl = af.df.to_float()
    return af.fl


def _stored_fill_null(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.fn = af.df.fill_null(1.0)
    return af.fn


def _stored_fill_nan(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.fn = af.df.fill_nan(1.0)
    return af.fn


def _stored_clip(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.cl = af.df.clip(0.0, 1.0)
    return af.cl


def _stored_cast(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.ca = af.df.polars_native().cast(pl.Float64)
    return af.ca


def _stored_times_one(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.ti = af.df * 1.0
    return af.ti


def _stored_one_times(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.ti = 1.0 * af.df
    return af.ti


def _stored_times_int_one(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.ti = af.df * 1
    return af.ti


def _stored_over_one(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.ov = af.df / 1.0
    return af.ov


def _chained_steps(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.ch = (af.df.round(6).clip(0.0, 1.0) * 1.0).to_float()
    return af.ch


def _alias_of_a_step(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.ro = af.df.round(6)
    af.al = af.ro
    return af.al


def _bare_factor(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    return af.df


REFUSED: list[tuple[str, Callable[[ActuarialFrame], object], str]] = [
    ("bare factor", _bare_factor, "df"),
    ("alias one hop", _alias_one_hop, "al"),
    ("alias two hops", _alias_two_hops, "a2"),
    ("alias three hops", _alias_three_hops, "a3"),
    ("alias after materialize", _alias_after_materialize, "al"),
    ("alias across materialize", _alias_across_materialize, "a2"),
    ("source since overwritten", _a_source_since_overwritten, "v"),
    ("stored round", _stored_round, "ro"),
    ("stored to_float", _stored_to_float, "fl"),
    ("stored fill_null", _stored_fill_null, "fn"),
    ("stored fill_nan", _stored_fill_nan, "fn"),
    ("stored clip", _stored_clip, "cl"),
    ("stored cast", _stored_cast, "ca"),
    ("stored times one", _stored_times_one, "ti"),
    ("stored one times", _stored_one_times, "ti"),
    ("stored times int one", _stored_times_int_one, "ti"),
    ("stored over one", _stored_over_one, "ov"),
    ("chained steps", _chained_steps, "ch"),
    ("alias of a step", _alias_of_a_step, "al"),
]


def _inline_round(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    return af.df.round(6)


def _inline_times_one(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    return af.df * 1.0


def _inline_one_times(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    return 1.0 * af.df


def _inline_over_one(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    return af.df / 1.0


def _inline_to_float(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    return af.df.to_float()


def _inline_fill_null(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    return af.df.fill_null(1.0)


def _inline_fill_nan(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    return af.df.fill_nan(1.0)


def _inline_clip(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    return af.df.clip(0.0, 1.0)


def _inline_cast(af: ActuarialFrame) -> object:
    af.df = CURVE_4PCT.discount_factor(af.ten)
    return af.df.polars_native().cast(pl.Float64)


def _inline_curve_call(af: ActuarialFrame) -> object:
    return CURVE_4PCT.discount_factor(af.ten) * 1.0


INLINE_REFUSED: list[tuple[str, Callable[[ActuarialFrame], object]]] = [
    ("inline round", _inline_round),
    ("inline times one", _inline_times_one),
    ("inline one times", _inline_one_times),
    ("inline over one", _inline_over_one),
    ("inline to_float", _inline_to_float),
    ("inline fill_null", _inline_fill_null),
    ("inline fill_nan", _inline_fill_nan),
    ("inline clip", _inline_clip),
    ("inline curve call and a step", _inline_curve_call),
]


@pytest.mark.parametrize("door", [d for _, d in DOORS], ids=DOOR_IDS)
@pytest.mark.parametrize(
    ("route", "column"),
    [(fn, col) for _, fn, col in REFUSED],
    ids=[name for name, _, _ in REFUSED],
)
def test_a_factor_stored_under_any_name_is_refused_by_the_name_the_model_passed(
    door: Door,
    route: Callable[[ActuarialFrame], object],
    column: str,
) -> None:
    af = frame()
    g = product(af)
    discount = route(af)
    with pytest.raises(
        ValidationError,
        match=rf"discount=af\.{column} reads a discount factor.*discount=curve",
    ):
        door(g, af, discount)


@pytest.mark.parametrize("door", [d for _, d in DOORS], ids=DOOR_IDS)
def test_a_native_cast_written_inline_is_refused_as_a_raw_expression(
    door: Door,
) -> None:
    """Inline raw Polars is refused at the door, before the walk reads it."""
    af = frame()
    g = product(af)
    discount = _inline_cast(af)
    with pytest.raises(ValidationError, match="raw polars expression"):
        door(g, af, discount)


@pytest.mark.parametrize("door", [d for _, d in DOORS], ids=DOOR_IDS)
@pytest.mark.parametrize(
    "route",
    [fn for _, fn in INLINE_REFUSED],
    ids=[name for name, _ in INLINE_REFUSED],
)
def test_a_step_of_a_factor_written_inline_is_refused(
    door: Door,
    route: Callable[[ActuarialFrame], object],
) -> None:
    af = frame()
    g = product(af)
    discount = route(af)
    with pytest.raises(ValidationError, match=r"reads a discount factor"):
        door(g, af, discount)


def test_a_factor_kept_through_continue_from_is_refused_by_its_own_definition() -> None:
    """A column still holding the values the frame calculated keeps its account."""
    af = frame()
    af.df = CURVE_4PCT.discount_factor(af.ten)
    values = af.collect()
    back = ActuarialFrame(values, continue_from=af)
    g = product(back)
    back.al = back.df
    with pytest.raises(ValidationError, match=r"discount=af\.al reads a discount"):
        g.reserve(back, given="a", discount=back.al)


# ---- The move each refusal names values the product ----


@pytest.mark.parametrize("door", [d for _, d in DOORS], ids=DOOR_IDS)
def test_the_move_a_refusal_names_values_the_product(door: Door) -> None:
    """Pass the Curve: the same flat 4% the factor was read at, whole."""
    af = frame()
    g = product(af)
    af.v = door(g, af, CURVE_4PCT)
    assert _value(af) == pytest.approx(VALUE_AT_4PCT, rel=1e-9)


# ---- What must keep answering, each with its hand value ----


@pytest.mark.parametrize("door", [d for _, d in DOORS], ids=DOOR_IDS)
@pytest.mark.parametrize(
    "shape",
    ["stored", "inline_over_the_column"],
)
def test_a_true_rate_derived_from_a_factor_answers_at_the_rate(
    door: Door, shape: str
) -> None:
    """(1 / df) ** (1 / ten) - 1 is 4%; the verifier's 210.937 by hand."""
    af = frame()
    g = product(af)
    af.df = CURVE_4PCT.discount_factor(af.ten)
    rate: object
    if shape == "stored":
        af.tr = (1.0 / af.df) ** (1.0 / af.ten) - 1.0
        rate = af.tr
    else:
        rate = (1.0 / af.df) ** (1.0 / af.ten) - 1.0
    af.v = door(g, af, rate)
    assert _value(af) == pytest.approx(VALUE_AT_4PCT, rel=1e-9)


def test_an_alias_is_read_at_its_own_line_a_rate_then_a_factor_values_at_the_rate() -> (
    None
):
    """af.v was 4% when it was written; a later af.df does not move it."""
    af = frame()
    g = product(af)
    af.df = 0.04
    af.v_alias = af.df
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.v = g.reserve(af, given="a", discount=af.v_alias)
    assert _value(af) == pytest.approx(VALUE_AT_4PCT, rel=1e-9)


def test_a_column_in_a_with_columns_is_read_as_it_stood_before_the_call() -> None:
    """Two lines of one batch: af.al reads af.df at 4%, however af.df ends up."""
    af = frame()
    af.df = 0.04
    af.factor = CURVE_4PCT.discount_factor(af.ten)
    af = af.with_columns(pl.col("factor").alias("df"), pl.col("df").alias("al"))
    g = product(af)
    af.v = g.reserve(af, given="a", discount=af.al)
    assert _value(af) == pytest.approx(VALUE_AT_4PCT, rel=1e-9)


def test_a_with_columns_alias_of_a_factor_is_refused() -> None:
    af = frame()
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af = af.with_columns(pl.col("df").alias("al"))
    g = product(af)
    with pytest.raises(ValidationError, match=r"discount=af\.al reads a discount"):
        g.reserve(af, given="a", discount=af.al)


def test_a_native_alias_and_a_native_cast_of_a_factor_are_refused() -> None:
    af = frame()
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.al = pl.col("df")
    af.ca = pl.col("df").cast(pl.Float32)
    g = product(af)
    with pytest.raises(ValidationError, match=r"discount=af\.al reads a discount"):
        g.reserve(af, given="a", discount=af.al)
    with pytest.raises(ValidationError, match=r"discount=af\.ca reads a discount"):
        g.reserve(af, given="a", discount=af.ca)


def test_a_rename_is_an_alias() -> None:
    af = frame()
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af = af.rename({"df": "renamed"})
    g = product(af)
    with pytest.raises(ValidationError, match=r"discount=af\.renamed reads a discount"):
        g.reserve(af, given="a", discount=af.renamed)


def test_a_column_that_came_back_changed_is_data_and_reads_as_a_rate() -> None:
    """A column continue_from= cannot vouch for is data: its value is the rate."""
    af = frame()
    af.tmp = 0.5
    values = af.collect().with_columns(pl.lit(0.04).alias("tmp"))
    back = ActuarialFrame(values, continue_from=af)
    g = product(back)
    back.v = g.reserve(back, given="a", discount=back.tmp)
    assert _value(back) == pytest.approx(VALUE_AT_4PCT, rel=1e-9)


def test_a_data_column_of_factors_is_read_as_a_rate() -> None:
    """Section 17.2's stated residue: the door has nothing to trace."""
    af = ActuarialFrame(BOOK.with_columns(pl.lit(DF2).alias("df_data"))).projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value="term",
        frequency="monthly",
    )
    g = product(af)
    af.v = g.reserve(af, given="a", discount=af.df_data)
    assert _value(af) == pytest.approx(VALUE_AT_DF2, rel=1e-9)


def test_a_float_is_read_as_a_rate_whatever_it_holds() -> None:
    af = frame()
    g = product(af)
    af.v = g.reserve(af, given="a", discount=DF2)
    assert _value(af) == pytest.approx(VALUE_AT_DF2, rel=1e-9)


def test_a_number_and_a_rate_column_and_a_spot_rate_answer() -> None:
    af = frame()
    af.rate = 0.04
    af.rate2 = af.rate.round(6)
    af.spot = CURVE_4PCT.spot_rate(af.ten)
    g = product(af)
    af.v = g.reserve(af, given="a", discount=af.rate2)
    assert _value(af) == pytest.approx(VALUE_AT_4PCT, rel=1e-9)
    af.w = g.reserve(af, given="a", discount=af.spot)
    assert af.collect()["w"].item() == pytest.approx(VALUE_AT_4PCT, rel=1e-9)


# ---- Off the list: a step that moves the value leaves a rate, as disclosed ----


def test_a_multiple_of_a_factor_is_off_the_list_and_reads_as_a_rate() -> None:
    """af.df * 2 is not a factor the door can name: section 17.2 says so."""
    af = frame()
    af.df = CURVE_4PCT.discount_factor(af.ten)
    g = product(af)
    twice = sum(
        0.98**t * 0.02 * 1000.0 * (1.0 + 2 * DF2) ** (-(t + 1) / 12) for t in range(12)
    )
    af.tw = af.df * 2.0
    af.v = g.reserve(af, given="a", discount=af.tw)
    assert _value(af) == pytest.approx(twice, rel=1e-9)


def test_when_then_of_a_factor_is_off_the_list() -> None:
    """A branch is not on the list: the door reads it as a rate today."""
    af = frame()
    af.df = CURVE_4PCT.discount_factor(af.ten)
    g = product(af)
    af.v = g.reserve(
        af,
        given="a",
        discount=when(af.ten > 0.0).then(af.df).otherwise(0.04),
    )
    assert _value(af) == pytest.approx(VALUE_AT_DF2, rel=1e-9)


# ---- A step written in raw Polars: the engine's own account of each ----

# Each spelling, the account the engine writes for it, and the walk's answer
# for a factor. The accounts are pinned so an engine that writes one
# differently fails here, instead of passing a factor as a rate.
_COL = {"Column": "x"}
_F1 = {"Literal": {"Dyn": {"Float": 1.0}}}
_NATIVE_STEPS: list[tuple[str, Callable[[pl.Expr], pl.Expr], object]] = [
    ("alias", lambda e: e.alias("y"), {"Alias": [_COL, "y"]}),
    (
        "suffix",
        lambda e: e.name.suffix("_y"),
        {"RenameAlias": {"function": {"Suffix": "_y"}, "expr": _COL}},
    ),
    (
        "round",
        lambda e: e.round(6),
        {
            "Function": {
                "input": [_COL],
                "function": {"Round": {"decimals": 6, "mode": "HalfToEven"}},
            }
        },
    ),
    (
        "cast",
        lambda e: e.cast(pl.Float64),
        {
            "Cast": {
                "expr": _COL,
                "dtype": {"Literal": "Float64"},
                "options": "Strict",
            }
        },
    ),
    (
        "times one",
        lambda e: e * 1.0,
        {"BinaryExpr": {"left": _COL, "op": "Multiply", "right": _F1}},
    ),
    (
        "one times",
        lambda e: 1.0 * e,
        {"BinaryExpr": {"left": _F1, "op": "Multiply", "right": _COL}},
    ),
    (
        "over one",
        lambda e: e / 1.0,
        {"BinaryExpr": {"left": _COL, "op": "TrueDivide", "right": _F1}},
    ),
    (
        "clip",
        lambda e: e.clip(0.0, 1.0),
        {
            "Function": {
                "input": [
                    _COL,
                    {"Literal": {"Dyn": {"Float": 0.0}}},
                    {"Literal": {"Dyn": {"Float": 1.0}}},
                ],
                "function": {"Clip": {"has_min": True, "has_max": True}},
            }
        },
    ),
    (
        "fill_null",
        lambda e: e.fill_null(1.0),
        {"Function": {"input": [_COL, _F1], "function": "FillNull"}},
    ),
    (
        "fill_nan",
        lambda e: e.fill_nan(1.0),
        {
            "Ternary": {
                "predicate": {
                    "BinaryExpr": {
                        "left": {
                            "Function": {
                                "input": [_COL],
                                "function": {"Boolean": "IsNotNan"},
                            }
                        },
                        "op": "Or",
                        "right": {
                            "Function": {
                                "input": [_COL],
                                "function": {"Boolean": "IsNull"},
                            }
                        },
                    }
                },
                "truthy": _COL,
                "falsy": _F1,
            }
        },
    ),
]
_NATIVE_IDS = [name for name, _, _ in _NATIVE_STEPS]


@pytest.mark.parametrize(("name", "step", "account"), _NATIVE_STEPS, ids=_NATIVE_IDS)
def test_the_engine_still_writes_each_step_the_door_reads(
    name: str, step: Callable[[pl.Expr], pl.Expr], account: object
) -> None:
    """Fail loudly if Polars changes a shape: the door would read a factor as a rate."""
    assert json.loads(step(pl.col("x")).meta.serialize(format="json")) == account, name


def _native_column(
    af: ActuarialFrame, step: Callable[[pl.Expr], pl.Expr]
) -> ActuarialFrame:
    """Store ``step`` of af.base as af.stepped, through the door that spelling needs."""
    expr = step(pl.col("base"))
    if "name.suffix" in str(expr):
        af = af.with_columns(expr)
        af.stepped = af.base_y
        return af
    af.stepped = expr.alias("stepped")
    return af


@pytest.mark.parametrize("door", [d for _, d in DOORS], ids=DOOR_IDS)
@pytest.mark.parametrize("step", [s for _, s, _ in _NATIVE_STEPS], ids=_NATIVE_IDS)
def test_a_factor_through_a_raw_polars_step_is_refused(
    door: Door, step: Callable[[pl.Expr], pl.Expr]
) -> None:
    af = frame()
    af.base = CURVE_4PCT.discount_factor(af.ten)
    af = _native_column(af, step)
    g = product(af)
    with pytest.raises(ValidationError, match=r"discount=af\.stepped reads a discount"):
        door(g, af, af.stepped)


@pytest.mark.parametrize("step", [s for _, s, _ in _NATIVE_STEPS], ids=_NATIVE_IDS)
def test_a_rate_through_a_raw_polars_step_answers_at_the_rate(
    step: Callable[[pl.Expr], pl.Expr],
) -> None:
    af = frame()
    af.base = 0.04
    af = _native_column(af, step)
    g = product(af)
    af.v = g.reserve(af, given="a", discount=af.stepped)
    assert _value(af) == pytest.approx(VALUE_AT_4PCT, rel=1e-9)


def test_a_chain_of_raw_polars_steps_is_followed_to_the_factor() -> None:
    af = frame()
    g = product(af)
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.ch = pl.col("df").round(6).clip(0.0, 1.0).cast(pl.Float64) * 1.0
    with pytest.raises(ValidationError, match=r"discount=af\.ch reads a discount"):
        g.reserve(af, given="a", discount=af.ch)


def test_a_with_columns_raw_round_of_a_factor_is_refused() -> None:
    af = frame()
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af = af.with_columns(pl.col("df").round(6).alias("x"))
    g = product(af)
    with pytest.raises(ValidationError, match=r"discount=af\.x reads a discount"):
        g.reserve(af, given="a", discount=af.x)


@pytest.mark.parametrize(
    ("off_the_list", "rate"),
    [
        (lambda e: e * 1.0000000001, DF2 * 1.0000000001),
        (lambda e: e.abs(), DF2),
        (lambda e: e.cast(pl.Float64) * 2.0, DF2 * 2.0),
    ],
    ids=["a literal near one", "abs", "a scale after a cast"],
)
def test_a_raw_polars_step_off_the_list_reads_as_a_rate(
    off_the_list: Callable[[pl.Expr], pl.Expr], rate: float
) -> None:
    """The factor is read where it can be traced no further: the disclosed residue."""
    af = frame()
    g = product(af)
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.x = off_the_list(pl.col("df")).alias("x")
    af.v = g.reserve(af, given="a", discount=af.x)
    hand = sum(
        0.98**t * 0.02 * 1000.0 * (1.0 + rate) ** (-(t + 1) / 12) for t in range(12)
    )
    assert _value(af) == pytest.approx(hand, rel=1e-9)


# ---- A write past the frame's doors ----


def test_a_write_past_the_doors_stops_the_walk_and_reads_as_a_rate() -> None:
    """The frame cannot read what the write defined: it does not trace past it."""
    af = frame()
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af._df = af._df.with_columns(pl.lit(0.04).alias("df"))  # noqa: SLF001
    g = product(af)
    af.v = g.reserve(af, given="a", discount=af.df)
    assert _value(af) == pytest.approx(VALUE_AT_4PCT, rel=1e-9)


def test_an_alias_written_before_a_write_past_the_doors_keeps_its_definition() -> None:
    """At the alias's own line af.df was the factor; a later write does not move it."""
    af = frame()
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af.al = af.df
    af._df = af._df.with_columns(pl.lit(0.04).alias("df"))  # noqa: SLF001
    g = product(af)
    with pytest.raises(ValidationError, match=r"discount=af\.al reads a discount"):
        g.reserve(af, given="a", discount=af.al)


def test_an_alias_written_after_a_write_past_the_doors_reads_as_a_rate() -> None:
    af = frame()
    af.df = CURVE_4PCT.discount_factor(af.ten)
    af._df = af._df.with_columns(pl.lit(0.04).alias("df"))  # noqa: SLF001
    af.al = af.df
    g = product(af)
    af.v = g.reserve(af, given="a", discount=af.al)
    assert _value(af) == pytest.approx(VALUE_AT_4PCT, rel=1e-9)
