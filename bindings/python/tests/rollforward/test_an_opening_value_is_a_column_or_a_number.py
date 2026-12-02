# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A state opens at one column of the frame or at one number, and nothing else.

A compiled rollforward is identified by what it reads, and an opening value
that is any other expression could only be recorded as an engine's display
text -- which drops arguments. ``pl.col("av_init").round(2)`` and
``.round(0)`` both print ``col("av_init").round()``, so the two machines got
one compiled identity, and in one process the second compiled ran the
first's numbers. An expression is now refused at compile time under the
state's name, with the move that puts it in a column first; a number is
recorded as the number it is.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.frame.graph.rollforward_ir import machine_body
from gaspatchio.rollforward import compile_rollforward

if TYPE_CHECKING:
    from collections.abc import Callable

    from gaspatchio.rollforward._compiled import CompiledRollforward


def _frame() -> ActuarialFrame:
    af = ActuarialFrame(
        {
            "av_init": [100_000.4567],
            "load": [0.95],
            "rate": [[0.01, 0.01]],
        }
    )
    return af.projection.set(
        start_date=date(2025, 1, 31), n_periods=2, frequency="monthly"
    )


def _compiled(af: ActuarialFrame, opening: Any) -> CompiledRollforward:  # noqa: ANN401 -- every spelling a reader might write
    builder = af.projection.rollforward(states={"av": opening})
    builder["av"].grow(af["rate"], label="growth")
    return compile_rollforward(builder)


def _body(compiled: CompiledRollforward) -> dict[str, Any]:
    return machine_body(compiled.ir)


def _values(af: ActuarialFrame, compiled: CompiledRollforward) -> list[float]:
    af.av = compiled.expr_for("av")
    return af.collect()["av"].to_list()[0]


_THE_MOVE = r"(?i)assign it to a column first"


@pytest.mark.parametrize("decimals", [2, 0])
def test_two_roundings_are_refused_not_confused(decimals: int) -> None:
    """Both roundings printed alike, so both got the first one's machine."""
    af = _frame()

    with pytest.raises(NotImplementedError, match=_THE_MOVE) as refusal:
        _compiled(af, pl.col("av_init").round(decimals))

    message = str(refusal.value)
    assert "'av'" in message
    assert "af.av_open" in message
    assert "states={'av': af.av_open}" in message


@pytest.mark.parametrize(
    "opening",
    [
        lambda _af: pl.col("av_init") * pl.col("load"),
        lambda af: af.av_init * 0.95,
        lambda _af: (pl.col("av_init") * 1.0).alias("x"),
        lambda _af: pl.col("av_init").sqrt(),
    ],
    ids=[
        "two-columns",
        "a-proxy-times-a-number",
        "an-aliased-expression",
        "a-wrapping",
    ],
)
def test_an_expression_over_columns_is_refused(
    opening: Callable[[ActuarialFrame], object],
) -> None:
    af = _frame()

    with pytest.raises(NotImplementedError, match=_THE_MOVE) as refusal:
        _compiled(af, opening(af))

    message = str(refusal.value)
    assert "opening value of state 'av'" in message
    assert "af.av_open" in message


def test_a_number_opens_a_portable_machine() -> None:
    af = _frame()
    compiled = _compiled(af, 1000.0)
    body = _body(compiled)

    assert body["states"] == [{"name": "av", "init": {"op": "lit", "value": 1000.0}}]
    assert body["engine_binding"] == "portable"
    assert _values(af, compiled) == pytest.approx([1010.0, 1020.1])


def test_an_int_and_a_float_are_one_machine() -> None:
    as_int = _compiled(_frame(), 1000)
    as_float = _compiled(_frame(), 1000.0)

    assert as_int.fingerprint() == as_float.fingerprint()
    assert _body(as_int)["states"] == _body(as_float)["states"]
    assert _values(_frame(), as_int) == _values(_frame(), as_float)


def test_pl_lit_of_a_number_is_a_number() -> None:
    as_lit = _compiled(_frame(), pl.lit(1000.0))
    as_int_lit = _compiled(_frame(), pl.lit(1000))
    as_aliased = _compiled(_frame(), pl.lit(1000.0).alias("opening"))
    as_float = _compiled(_frame(), 1000.0)

    assert as_lit.fingerprint() == as_float.fingerprint()
    assert as_int_lit.fingerprint() == as_float.fingerprint()
    assert as_aliased.fingerprint() == as_float.fingerprint()
    assert _body(as_lit)["states"][0]["init"] == {"op": "lit", "value": 1000.0}


def test_two_numbers_are_two_machines() -> None:
    """The identity a number carries is the number, not a rounding of it."""
    one = _compiled(_frame(), 1000.123456789012)
    other = _compiled(_frame(), 1000.123456789013)

    assert one.fingerprint() != other.fingerprint()


@pytest.mark.parametrize(
    ("opening", "named"),
    [
        (float("nan"), "nan"),
        (float("inf"), "inf"),
        (float("-inf"), "-inf"),
        (pl.lit(float("nan")), "nan"),
        (True, "True"),
        (pl.lit(value=True), "True"),
    ],
    ids=["nan", "inf", "-inf", "pl.lit-nan", "true", "pl.lit-true"],
)
def test_a_non_finite_or_boolean_opening_is_refused(
    opening: object, named: str
) -> None:
    with pytest.raises(NotImplementedError, match="opening value of state 'av'") as r:
        _compiled(_frame(), opening)

    assert named in str(r.value)


def test_a_bare_string_opening_is_refused() -> None:
    """A string could be a column's name or a value, so it is not guessed."""
    with pytest.raises(NotImplementedError, match="bare string") as refusal:
        _compiled(_frame(), "av_init")

    assert 'af["av_init"]' in str(refusal.value)


def test_a_column_still_opens() -> None:
    af = _frame()
    for opening in (af["av_init"], pl.col("av_init"), af.av_init):
        compiled = _compiled(af, opening)
        assert _body(compiled)["states"] == [
            {"name": "av", "init": {"op": "col", "name": "av_init"}}
        ]


def test_another_states_running_value_is_refused_with_a_move_that_runs() -> None:
    """A running value has no column until the machine has run.

    Compiled, a state opened at ``av@bop`` failed only when the model
    collected, naming a column that is not there. It is refused when the
    machine is compiled, and the move -- open it where ``av`` opens -- runs.
    """
    af = _frame()
    builder = af.projection.rollforward(
        states={"av": af["av_init"], "base": pl.col("av@bop")}
    )
    builder["av"].grow(af["rate"], label="growth")

    with pytest.raises(NotImplementedError, match="opening value of state 'base'") as r:
        compile_rollforward(builder)

    message = str(r.value)
    assert "'av@bop', the running value of state 'av'" in message
    assert """states={'av': af["av_init"], 'base': af["av_init"]}""" in message

    followed = af.projection.rollforward(
        states={"av": af["av_init"], "base": af["av_init"]}
    )
    followed["av"].grow(af["rate"], label="growth")
    compiled = compile_rollforward(followed)
    af.base = compiled.expr_for("base")
    assert af.collect()["base"].to_list()[0] == pytest.approx([100_000.4567] * 2)


def test_a_running_value_after_the_first_point_is_not_offered_as_the_opening() -> None:
    """``av@eop`` at the first period is a period's growth on, not ``av``'s opening.

    Naming ``av``'s opening as the move would hand the reader a number one
    period's movements short of what they wrote, and one that looks right.
    """
    af = _frame()
    builder = af.projection.rollforward(states={"av": 500, "base": pl.col("av@eop")})
    builder["av"].grow(af["rate"], label="growth")

    with pytest.raises(NotImplementedError, match="opening value of state 'base'") as r:
        compile_rollforward(builder)

    message = str(r.value)
    assert "'av@eop', the running value of state 'av'" in message
    assert "500.0" not in message
    assert "first period" not in message
    assert """states={'base': af["<column>"]}""" in message


def test_a_state_opened_at_its_own_running_value_is_refused() -> None:
    with pytest.raises(NotImplementedError, match="running value of state 'av'") as r:
        _compiled(_frame(), pl.col("av@bop"))

    assert """states={'av': af["<column>"]}""" in str(r.value)


def test_arithmetic_over_a_running_value_names_no_route_that_opens() -> None:
    """The operation refusals' 'a bare pl.col() of it' is no opening value."""
    af = _frame()
    builder = af.projection.rollforward(
        states={"av": af["av_init"], "base": pl.col("av@bop") * 2}
    )
    builder["av"].grow(af["rate"], label="growth")

    with pytest.raises(NotImplementedError, match="'av@bop' is a running balance") as r:
        compile_rollforward(builder)

    assert "bare pl.col()" not in str(r.value)


def test_the_first_compiled_no_longer_answers_for_the_second() -> None:
    """The repro: two openings in one process each run their own numbers."""
    af = _frame()
    af.av_open_2 = af.av_init.round(2)
    af.av_open_0 = af.av_init.round(0)

    two = _compiled(af, af.av_open_2)
    zero = _compiled(af, af.av_open_0)

    assert two.fingerprint() != zero.fingerprint()
    af.two = two.expr_for("av")
    af.zero = zero.expr_for("av")
    out = af.collect()
    assert out["two"].to_list()[0][0] == pytest.approx(100_000.46 * 1.01)
    assert out["zero"].to_list()[0][0] == pytest.approx(100_000.0 * 1.01)


def test_the_move_names_a_column_the_state_can_spell() -> None:
    """A state named with a space gets a move it can be written with."""
    af = _frame()
    builder = af.projection.rollforward(
        states={"fund value": pl.col("av_init").round(2)}
    )
    builder["fund value"].grow(af["rate"], label="growth")

    with pytest.raises(NotImplementedError, match=_THE_MOVE) as refusal:
        compile_rollforward(builder)

    assert """af["fund value_open"]""" in str(refusal.value)


def test_the_move_for_an_underscored_state_can_be_followed() -> None:
    """``af._av_open`` is no attribute of the frame, so the move brackets it."""
    af = _frame()
    builder = af.projection.rollforward(states={"_av": pl.col("av_init").round(2)})
    builder["_av"].grow(af["rate"], label="growth")

    with pytest.raises(NotImplementedError, match=_THE_MOVE) as refusal:
        compile_rollforward(builder)

    message = str(refusal.value)
    assert """af["_av_open"] = <the expression>""" in message
    assert """states={'_av': af["_av_open"]}""" in message
    af["_av_open"] = af.av_init.round(2)
    followed = af.projection.rollforward(states={"_av": af["_av_open"]})
    followed["_av"].grow(af["rate"], label="growth")
    af.fund = compile_rollforward(followed).expr_for("_av")
    assert af.collect()["fund"].to_list()[0][0] == pytest.approx(100_000.46 * 1.01)


@pytest.mark.parametrize(
    ("opening", "reason", "move"),
    [
        (pl.lit(None), "a null, which holds no value", "states={'av': 0.0}"),
        (
            pl.lit("1000"),
            "text, and text is not read as a number",
            "states={'av': 1000.0}",
        ),
        (pl.lit("ten"), "text, and text is not read as a number", 'af["<column>"]'),
        (pl.lit([1000.0]), "[1000.0]: a list", "one number for every policy"),
        (pl.lit(Decimal("1000.5")), "a decimal", "states={'av': 1000.5}"),
        (Decimal("1000.5"), "a decimal", "states={'av': 1000.5}"),
        (True, "a true/false flag", 'af["<column>"]'),
        (float("nan"), "not finite", 'af["<column>"]'),
    ],
    ids=[
        "null",
        "text-number",
        "text",
        "list",
        "pl.lit-decimal",
        "decimal",
        "flag",
        "nan",
    ],
)
def test_a_value_that_is_no_amount_is_told_why(
    opening: object, reason: str, move: str
) -> None:
    with pytest.raises(NotImplementedError, match="opening value of state 'av'") as r:
        _compiled(_frame(), opening)

    message = str(r.value)
    assert reason in message
    assert move in message
    assert "flag" not in message or reason.startswith("a true/false")


def test_a_number_beyond_a_float_is_refused_by_name() -> None:
    """Not Polars's 'integer too large for Polars'."""
    with pytest.raises(NotImplementedError, match="opening value of state 'av'") as r:
        _compiled(_frame(), 10**400)

    assert "401 digits" in str(r.value)


def test_an_expression_reading_the_frame_is_given_no_value() -> None:
    """``pl.len()`` reads no column and is the row count, not 0.0."""
    with pytest.raises(NotImplementedError, match=_THE_MOVE) as r:
        _compiled(_frame(), pl.len())

    message = str(r.value)
    assert "reads no column" not in message
    assert "states={'av': af.av_open}" in message


@pytest.mark.parametrize(
    ("opening", "number"),
    [(-pl.lit(1000.0), "-1000.0"), (pl.lit(1000).cast(pl.Float64), "1000.0")],
    ids=["negated", "cast"],
)
def test_a_constant_expression_is_told_to_write_its_number(
    opening: pl.Expr, number: str
) -> None:
    with pytest.raises(NotImplementedError, match="reads no column") as r:
        _compiled(_frame(), opening)

    assert f"states={{'av': {number}}}" in str(r.value)


def test_explain_shows_the_number_a_state_opens_at() -> None:
    """A number is written as one: the annotation admits it, explain() shows it."""
    af = _frame()
    builder = af.projection.rollforward(states={"av": 1000})
    builder["av"].grow(af["rate"], label="growth")
    explained = compile_rollforward(builder).explain()

    assert "av:  init=1000.0" in explained
    assert "dyn float" not in explained


def test_an_aliased_column_opens_at_that_column() -> None:
    """An alias renames the output only, so the machine is the bare column's."""
    aliased = _compiled(_frame(), pl.col("av_init").alias("start"))
    bare = _compiled(_frame(), pl.col("av_init"))

    assert aliased.fingerprint() == bare.fingerprint()
    assert _body(aliased)["states"] == _body(bare)["states"]
    assert _values(_frame(), aliased) == _values(_frame(), bare)


def test_a_one_value_series_literal_opens_at_its_value() -> None:
    """A literal holding one value is that number, so two such are two machines."""
    one = _compiled(_frame(), pl.lit(pl.Series([1000.0])))
    two = _compiled(_frame(), pl.lit(pl.Series([2000.0])))

    assert one.fingerprint() == _compiled(_frame(), 1000.0).fingerprint()
    assert one.fingerprint() != two.fingerprint()
    assert _values(_frame(), one) == pytest.approx([1010.0, 1020.1])


def test_a_literal_of_several_values_is_refused_as_a_list() -> None:
    """Several values in one literal name the list, not the expression type."""
    with pytest.raises(NotImplementedError) as refused:
        _compiled(_frame(), pl.lit(pl.Series([1000.0, 2000.0])))

    message = str(refused.value)
    assert "[1000.0, 2000.0]" in message
    assert "a list, and a state opens at one value for each policy" in message
    assert "a Expr" not in message
