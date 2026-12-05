# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The worked income protection product, declared on a projected monthly frame.

This is the declaration the prototype's reconciliation gates read: 40
policies projected monthly to age 65, attained age a per-period column, and
claim termination select by age at claim and months on claim for 24 months,
then ultimate by attained age. Declared on the core, every tree must stay
whole -- the clock's leaves where the rates read them, the frame's columns
where they read those -- and compile to a payload the format accepts.
"""

from __future__ import annotations

import datetime

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when
from gaspatchio._semantic.ir import (
    AtEntry,
    BinOp,
    Call,
    Lit,
    TimeIn,
    WhenThen,
    cell_leaves,
    col_refs,
)
from gaspatchio.assumptions import Table
from gaspatchio.multistate import StateGraph
from gaspatchio.multistate._compile import compile_product
from tests.multistate import ip_basis
from tests.multistate.payloads import format_breaches

SELECT = ip_basis.SELECT_MONTHS
VALUATION = datetime.date(2026, 1, 1)


@pytest.fixture(scope="module")
def tables() -> dict[str, Table]:
    act = ip_basis.active_rates()

    def by_age(name: str, value: str) -> Table:
        return Table(
            name=f"dlr_declaration_{name}",
            source=act,
            dimensions={"age": "age"},
            value=value,
        )

    return {
        "ix": by_age("ix", "ix_m"),
        "wx": by_age("wx", "wx_m"),
        "qx": by_age("qx", "qx_m"),
        "select": Table(
            name="dlr_declaration_ctr_select",
            source=ip_basis.ctr_select(),
            dimensions={"age_at_claim": "age_at_claim", "claim_month": "claim_month"},
            value="ctr",
        ),
        "ultimate": Table(
            name="dlr_declaration_ctr_ultimate",
            source=ip_basis.ctr_ultimate(),
            dimensions={"age": "age"},
            value="ctr",
        ),
    }


@pytest.fixture
def af() -> ActuarialFrame:
    """Project the 40 policies monthly to age 65, with attained age by month."""
    book = ip_basis.model_points(40, seed=7).with_columns(
        monthly_premium=pl.col("monthly_benefit") * 0.03,
        recovery_share=pl.lit(0.6),
    )
    frame = ActuarialFrame(book)
    frame = frame.projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    frame.attained_age = frame.issue_age + frame.month // 12
    return frame


def declare(  # noqa: PLR0913 -- the declaration's knobs
    af: ActuarialFrame,
    tables: dict[str, Table],
    *,
    ultimate_after: int | None = None,
    recovers: bool = False,
    collects_premium: bool = False,
    months_on_claim_offset: int = 0,
    pays_benefit: bool = True,
    benefit_months: object = None,
    benefit_timing: str = "beginning_of_period",
    inert_key: bool = False,
    intensities: bool = False,
) -> StateGraph:
    """Declare income protection on the book's frame, as the gates do.

    ``benefit_months`` pays the benefit only while the months on claim are
    fewer: a number, or a column the tree cannot read ahead.
    ``benefit_timing`` is when the benefit is paid in a month on claim; the
    basis pays it at the start. ``inert_key`` multiplies the incidence rate by
    ``1.0 + 0.0 * af.inert_key``: a factor of exactly 1.0 that reads a column
    holding a different value for every policy, so each policy folds alone and
    every rate keeps its bits. ``intensities`` declares the same rates as annual
    forces rather than per-period probabilities.
    """
    states = ["active", "disabled", "lapsed", "dead"]
    if not recovers:
        states.append("off_claim")
    g = StateGraph("ip", states=states)
    g.clock("disabled", ultimate_after=ultimate_after)

    on_claim = g.time_in("disabled")
    if months_on_claim_offset:
        on_claim = on_claim + months_on_claim_offset
    age_at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    # Clip the select key: when() evaluates the select branch on every cell.
    select = tables["select"].lookup(
        age_at_claim=age_at_claim, claim_month=on_claim.clip(0, SELECT - 1)
    )
    ctr = (
        when(on_claim < SELECT)
        .then(select)
        .otherwise(tables["ultimate"].lookup(age=af.attained_age))
    )

    incidence = tables["ix"].lookup(age=af.attained_age)
    if inert_key:
        incidence = incidence * (1.0 + 0.0 * af.inert_key)
    declared = g.intensity if intensities else g.probability
    declared("active", "disabled", incidence)
    declared("active", "lapsed", tables["wx"].lookup(age=af.attained_age))
    declared("active", "dead", tables["qx"].lookup(age=af.attained_age))
    if recovers:
        declared("disabled", "active", ctr * af.recovery_share)
        declared("disabled", "dead", ctr * (1 - af.recovery_share))
    else:
        declared("disabled", "off_claim", ctr)
    if pays_benefit:
        g.pays(
            af.monthly_benefit,
            while_in="disabled",
            timing=benefit_timing,
            name="benefit",
            pattern=None
            if benefit_months is None
            else when(g.time_in("disabled") < benefit_months).then(1.0).otherwise(0.0),
        )
    if collects_premium:
        g.collects(
            af.monthly_premium,
            while_in="active",
            timing="beginning_of_period",
            name="premium",
        )
    return g


def test_the_dlr_product_compiles_on_a_projected_frame(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    g = declare(af, tables)
    (ended,) = [edge for edge in g.edges if edge.src == "disabled"]
    assert isinstance(ended.rate, WhenThen)
    assert cell_leaves(ended.rate) == (TimeIn("disabled"), AtEntry("age_at_claim"))
    assert col_refs(ended.rate) == ("attained_age",)
    select = ended.rate.then
    assert isinstance(select, Call)
    assert select.args[1] == Call(
        "clip", (TimeIn("disabled"), Lit(0), Lit(SELECT - 1)), (("bounds", "both"),)
    )
    assert format_breaches(compile_product(g).product) == []


def test_termination_split_by_a_frame_column_compiles(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    g = declare(af, tables, recovers=True)
    ended = [edge for edge in g.edges if edge.src == "disabled"]
    assert [(edge.dst, cell_leaves(edge.rate)) for edge in ended] == [
        ("active", (TimeIn("disabled"), AtEntry("age_at_claim"))),
        ("dead", (TimeIn("disabled"), AtEntry("age_at_claim"))),
    ]
    assert format_breaches(compile_product(g).product) == []


def test_a_pooled_clock_compiles_with_its_select_period(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    product = compile_product(declare(af, tables, ultimate_after=24)).product
    assert product["clocks"] == {"disabled": {"ultimate_after": 24}}
    assert format_breaches(product) == []


def test_an_offset_on_the_clock_is_arithmetic_on_the_leaf(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    g = declare(af, tables, months_on_claim_offset=3)
    (ended,) = [edge for edge in g.edges if edge.src == "disabled"]
    assert isinstance(ended.rate, WhenThen)
    assert ended.rate.cond == BinOp(
        "lt", BinOp("add", TimeIn("disabled"), Lit(3)), Lit(SELECT)
    )


def test_the_premium_collected_while_active_compiles(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    product = compile_product(declare(af, tables, collects_premium=True)).product
    assert [(p["name"], p["sign"], p["timing"]) for p in product["payments"]] == [
        ("benefit", 1, "beginning_of_period"),
        ("premium", -1, "beginning_of_period"),
    ]
    assert format_breaches(product) == []


def test_an_inert_key_reads_a_column_per_policy_and_compiles(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """The incidence reads the key, so the fold groups on it; the payload is whole."""
    af.inert_key = af.policy_id * 1.0
    g = declare(af, tables, inert_key=True)
    (incidence,) = [edge for edge in g.edges if edge.dst == "disabled"]
    assert "inert_key" in col_refs(incidence.rate)
    assert format_breaches(compile_product(g).product) == []
