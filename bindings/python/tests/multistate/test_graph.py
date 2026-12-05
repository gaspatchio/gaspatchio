# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Declaring a multi-state product whose states may carry a months-in-state clock.

The income protection graph is the worked case: an active life disables,
lapses or dies; a disabled life recovers or dies, and its termination rates
and benefit read the months it has been on claim and its age at claim. Each
refusal states the actuarial concept and the fix, and fires at the call that
caused it, except those that need the whole graph (a clock or a payment on
an absorbing state, a graph with no moves), which fire in ``validate()``. A
graph no life need ever leave is accepted: a finite projection of any chain
is well defined.
"""

from __future__ import annotations

import math
import re

import numpy as np
import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when
from gaspatchio._semantic.ir import AtEntry, Col, Lit, TimeIn, cell_leaves, col_refs
from gaspatchio.assumptions import Table
from gaspatchio.curves import Curve
from gaspatchio.errors.validation import ValidationError
from gaspatchio.frame.lowering.ingress import to_node
from gaspatchio.mortality import MortalityTable
from gaspatchio.multistate import StateGraph

STATES = ["active", "disabled", "lapsed", "dead"]


@pytest.fixture(scope="module")
def tables() -> dict[str, Table]:
    """Small income protection basis: three age-keyed and two claim-keyed rates."""

    def by_age(name: str, rate: float) -> Table:
        return Table(
            name=name,
            source=pl.DataFrame({"age": [40, 41], "rate": [rate, rate * 1.1]}),
            dimensions={"age": "age"},
            value="rate",
        )

    def by_claim(name: str, rate: float) -> Table:
        return Table(
            name=name,
            source=pl.DataFrame(
                {
                    "age_at_claim": [40, 40, 41, 41],
                    "claim_month": [0, 1, 0, 1],
                    "rate": [rate, rate * 0.9, rate * 1.1, rate],
                }
            ),
            dimensions={"age_at_claim": "age_at_claim", "claim_month": "claim_month"},
            value="rate",
        )

    return {
        "ix": by_age("stategraph_test_ix", 0.002),
        "wx": by_age("stategraph_test_wx", 0.01),
        "qx": by_age("stategraph_test_qx", 0.001),
        "ctr_recovery": by_claim("stategraph_test_ctr_recovery", 0.05),
        "ctr_death": by_claim("stategraph_test_ctr_death", 0.004),
    }


@pytest.fixture
def af() -> ActuarialFrame:
    return ActuarialFrame(
        pl.DataFrame(
            {
                "policy_id": [1, 2],
                "attained_age": [40, 41],
                "monthly_benefit": [1000.0, 2500.0],
                "monthly_premium": [45.0, 80.0],
                "benefit_period_months": [24, 60],
                "sum_assured": [50_000.0, 90_000.0],
            }
        )
    )


def declare_ip(af: ActuarialFrame, tables: dict[str, Table]) -> StateGraph:
    """Declare the income protection graph as an actuary would write it."""
    g = StateGraph("ip", states=STATES)
    g.clock("disabled", ultimate_after=None)

    age_at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    on_claim = g.time_in("disabled")

    g.probability("active", "disabled", tables["ix"].lookup(age=af.attained_age))
    g.probability("active", "lapsed", tables["wx"].lookup(age=af.attained_age))
    g.probability("active", "dead", tables["qx"].lookup(age=af.attained_age))
    g.probability(
        "disabled",
        "active",
        tables["ctr_recovery"].lookup(age_at_claim=age_at_claim, claim_month=on_claim),
    )
    g.probability(
        "disabled",
        "dead",
        tables["ctr_death"].lookup(age_at_claim=age_at_claim, claim_month=on_claim),
    )

    g.pays(
        af.monthly_benefit,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
        pattern=when(on_claim < af.benefit_period_months).then(1.0).otherwise(0.0),
    )
    g.collects(
        af.monthly_premium,
        while_in="active",
        timing="beginning_of_period",
        name="premium",
    )
    return g


def two_exit_graph() -> StateGraph:
    """Smallest graph that validates: active and disabled both exit to dead."""
    g = StateGraph("di", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", 0.01)
    g.probability("active", "dead", 0.001)
    g.probability("disabled", "dead", 0.02)
    return g


# --- the declared graph --------------------------------------------------------


def test_income_protection_graph_declares_and_validates(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    g = declare_ip(af, tables)
    assert g.validate() is None

    assert g.name == "ip"
    assert g.states == ("active", "disabled", "lapsed", "dead")
    assert g.clocks == {"disabled": None}
    assert [(e.src, e.dst, e.kind) for e in g.edges] == [
        ("active", "disabled", "probability"),
        ("active", "lapsed", "probability"),
        ("active", "dead", "probability"),
        ("disabled", "active", "probability"),
        ("disabled", "dead", "probability"),
    ]
    recovery = g.edges[3].rate
    assert cell_leaves(recovery) == (AtEntry("age_at_claim"), TimeIn("disabled"))
    assert col_refs(recovery) == ()
    assert col_refs(g.edges[0].rate) == ("attained_age",)

    assert list(g.entries) == ["age_at_claim"]
    entry = g.entries["age_at_claim"]
    assert (entry.state, entry.name, entry.expr) == (
        "disabled",
        "age_at_claim",
        Col("attained_age"),
    )

    benefit, premium = g.payments
    assert (benefit.name, benefit.sign, benefit.while_in, benefit.on) == (
        "benefit",
        1,
        "disabled",
        None,
    )
    assert benefit.timing == "end_of_period"
    assert benefit.amount == Col("monthly_benefit")
    assert benefit.pattern is not None
    assert cell_leaves(benefit.pattern) == (TimeIn("disabled"),)
    assert col_refs(benefit.pattern) == ("benefit_period_months",)
    assert (premium.name, premium.sign, premium.while_in, premium.timing) == (
        "premium",
        -1,
        "active",
        "beginning_of_period",
    )
    assert premium.pattern is None

    assert g.is_absorbing("dead")
    assert g.is_absorbing("lapsed")
    assert not g.is_absorbing("active")
    assert not g.is_absorbing("disabled")


def test_mortality_by_age_at_claim_and_months_on_claim_declares_as_a_rate(
    af: ActuarialFrame,
) -> None:
    """Disabled lives' select mortality, read on the clock as a table's lookup is."""
    disabled_mortality = MortalityTable(
        table=Table(
            name="stategraph_test_disabled_mortality",
            source=pl.DataFrame(
                {
                    "age": [40, 40, 41, 41],
                    "duration": [1, 2, 1, 2],
                    "qx": [0.03, 0.02, 0.035, 0.025],
                }
            ),
            dimensions={"age": "age", "duration": "duration"},
            value="qx",
        ),
        age_basis="age_last_birthday",
        structure="select_ultimate",
        select_period=2,
    )
    g = StateGraph("ip", states=STATES)
    g.clock("disabled")
    age_at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    on_claim = g.time_in("disabled")
    g.probability(
        "disabled",
        "dead",
        disabled_mortality.at(age=age_at_claim, duration=on_claim + 1),  # type: ignore[arg-type]
    )
    g.pays(
        af.monthly_benefit,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
        pattern=Curve.from_zero_rates(
            tenors=[1.0, 5.0], rates=[0.03, 0.04]
        ).discount_factor(
            on_claim / 12  # type: ignore[arg-type]
        ),
    )
    (death,) = g.edges
    assert cell_leaves(death.rate) == (AtEntry("age_at_claim"), TimeIn("disabled"))
    (benefit,) = g.payments
    assert benefit.pattern is not None
    assert cell_leaves(benefit.pattern) == (TimeIn("disabled"),)


def test_time_in_and_at_entry_are_leaves_of_the_tree(af: ActuarialFrame) -> None:
    g = StateGraph("ip", states=STATES)
    g.clock("disabled")
    assert to_node(g.time_in("disabled")) == TimeIn("disabled")
    age_at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    assert to_node(age_at_claim) == AtEntry("age_at_claim")


def test_numbers_become_literal_rates_and_amounts() -> None:
    g = two_exit_graph()
    g.pays(100, while_in="disabled", timing="end_of_period", name="annuity")
    assert g.edges[0].rate == Lit(0.01)
    assert g.payments[0].amount == Lit(100.0)


def test_numpy_numbers_are_numbers_too() -> None:
    g = StateGraph("di", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", np.float64(0.01))
    g.probability("active", "dead", np.float32(0.5))
    g.probability("disabled", "dead", 0.02)
    g.pays(np.int64(100), while_in="disabled", timing="end_of_period", name="annuity")
    assert g.edges[0].rate == Lit(0.01)
    assert g.edges[1].rate == Lit(0.5)
    assert g.payments[0].amount == Lit(100.0)
    with pytest.raises(ValidationError):
        g.pays(np.True_, while_in="disabled", timing="end_of_period", name="flag")


@pytest.mark.parametrize("number", [math.nan, math.inf, -math.inf])
def test_a_number_that_is_not_finite_is_refused(number: float) -> None:
    g = StateGraph("di", states=["active", "disabled", "dead"])
    with pytest.raises(ValidationError, match="finite") as caught:
        g.probability("active", "dead", number)
    assert "'active' -> 'dead'" in str(caught.value)
    assert g.edges == []


def test_pooled_clock_records_its_select_period() -> None:
    g = StateGraph("ip", states=STATES)
    g.clock("disabled", ultimate_after=24)
    assert g.clocks == {"disabled": 24}


@pytest.mark.parametrize(
    "select_months",
    [np.int64(24), np.int32(24), np.int16(24), np.uint8(24)],
    ids=["int64", "int32", "int16", "uint8"],
)
def test_a_select_period_read_from_numpy_is_the_same_whole_number(
    select_months: object,
) -> None:
    """A basis read with ``to_numpy()`` or pandas gives numpy whole numbers."""
    as_written = two_exit_graph()
    as_written.clock("disabled", ultimate_after=24)
    from_numpy = two_exit_graph()
    from_numpy.clock("disabled", ultimate_after=select_months)  # type: ignore[arg-type]
    assert from_numpy.clocks == {"disabled": 24}
    assert type(from_numpy.clocks["disabled"]) is int
    assert from_numpy.fingerprint() == as_written.fingerprint()


# --- refusals at the call ------------------------------------------------------


def test_unknown_state_suggests_the_nearest_declared_name() -> None:
    g = StateGraph("ip", states=STATES)
    with pytest.raises(ValidationError) as caught:
        g.probability("active", "disbaled", 0.01)
    assert "unknown state 'disbaled'" in str(caught.value)
    assert "did you mean 'disabled'" in str(caught.value)
    assert isinstance(caught.value, ValueError)


def test_a_second_rate_on_the_same_edge_is_refused() -> None:
    g = StateGraph("ip", states=STATES)
    g.probability("active", "dead", 0.001)
    with pytest.raises(ValidationError, match="already declared"):
        g.probability("active", "dead", 0.002)


def test_one_state_cannot_mix_probabilities_and_intensities() -> None:
    """The refusal gives the conversion both ways, for one exit and for several.

    Swapping g.intensity for g.probability without converting would read a
    monthly probability as an annual force; the move says so, exactly.
    """
    g = StateGraph("ip", states=STATES)
    g.probability("active", "dead", 0.001)
    with pytest.raises(
        ValidationError, match="mixes probability and intensity"
    ) as caught:
        g.intensity("active", "lapsed", 0.12)
    message = str(caught.value)
    assert "(1 - exp(-h H)) λ / H" in message, message
    assert "-ln(1 - Q) q / (Q h)" in message, message
    assert "q = 1 - exp(-λ h)" in message, message
    assert "λ = -ln(1 - q) / h" in message, message
    assert "(1 - exp(-h H)) λ / H, or λ itself where H is 0," in message, message
    assert "-ln(1 - Q) q / (Q h), or q itself where Q is 0;" in message, message


def test_an_edge_back_into_its_own_state_is_refused() -> None:
    g = StateGraph("ip", states=STATES)
    with pytest.raises(ValidationError, match="1 - the sum of the exits"):
        g.probability("active", "active", 0.9)


def test_time_in_a_state_without_a_clock_is_refused() -> None:
    g = StateGraph("ip", states=STATES)
    with pytest.raises(ValidationError) as caught:
        g.time_in("active")
    assert "has no clock" in str(caught.value)
    assert "g.clock('active')" in str(caught.value)


def test_at_entry_on_a_state_without_a_clock_is_refused(af: ActuarialFrame) -> None:
    g = StateGraph("ip", states=STATES)
    with pytest.raises(ValidationError, match=re.escape("g.clock('disabled')")):
        g.at_entry("disabled", af.attained_age, name="age_at_claim")


def test_time_in_outside_its_own_state_is_refused() -> None:
    g = StateGraph("ip", states=STATES)
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    with pytest.raises(
        ValidationError, match="only in the edges out of 'disabled'"
    ) as caught:
        g.probability("active", "dead", 0.001 * (on_claim + 1))
    assert "'active' -> 'dead'" in str(caught.value)


def test_at_entry_outside_its_own_state_is_refused(af: ActuarialFrame) -> None:
    g = StateGraph("ip", states=STATES)
    g.clock("disabled")
    age_at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    with pytest.raises(
        ValidationError, match="only in the edges out of 'disabled'"
    ) as caught:
        g.probability("active", "dead", age_at_claim / 50_000)
    assert "age_at_claim" in str(caught.value)


def test_at_entry_name_used_twice_is_refused(af: ActuarialFrame) -> None:
    g = StateGraph("ip", states=STATES)
    g.clock("disabled")
    g.at_entry("disabled", af.attained_age, name="age_at_claim")
    with pytest.raises(ValidationError, match="already used"):
        g.at_entry("disabled", af.monthly_benefit, name="age_at_claim")


def test_at_entry_cannot_read_a_months_in_state_count() -> None:
    g = StateGraph("ip", states=STATES)
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    with pytest.raises(ValidationError, match="value at entry"):
        g.at_entry("disabled", on_claim, name="claim_month_at_entry")


def test_the_clock_is_described_in_periods_where_it_is_refused(
    af: ActuarialFrame,
) -> None:
    """The clock counts the projection's periods, which are months only monthly."""
    g = StateGraph("ip", states=STATES)
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    with pytest.raises(ValidationError) as caught:
        g.pays(
            af.monthly_benefit * (on_claim < 24),
            while_in="disabled",
            timing="end_of_period",
            name="benefit",
        )
    message = str(caught.value)
    assert "the periods a life has spent in 'disabled'" in message, message
    assert "depends on the periods in a state" in message, message
    with pytest.raises(ValidationError) as caught:
        g.clock("disabled")
    assert "one count of the periods spent in it" in str(caught.value)


def test_a_value_the_graph_never_issued_is_refused(af: ActuarialFrame) -> None:
    other = StateGraph("other", states=STATES)
    other.clock("active")
    other.clock("disabled")
    age_at_onset = other.at_entry("disabled", af.attained_age, name="age_at_onset")
    g = StateGraph("ip", states=STATES)
    g.clock("disabled")
    with pytest.raises(ValidationError, match=re.escape("g.at_entry")) as caught:
        g.probability("disabled", "dead", age_at_onset)
    assert "age_at_onset" in str(caught.value)
    with pytest.raises(ValidationError, match="has no clock"):
        g.probability("active", "dead", other.time_in("active"))
    assert g.edges == []


def test_a_bare_string_is_not_read_as_a_column() -> None:
    g = StateGraph("ip", states=STATES)
    with pytest.raises(ValidationError, match=re.escape("af.qx")) as caught:
        g.probability("active", "dead", "qx")  # type: ignore[arg-type]
    assert "pl.col" not in str(caught.value)


# A value per period written into a rate as a list, beside a column and a clock.
PER_PERIOD = [0.001 * (t + 1) for t in range(13)]
LISTS_IN_A_RATE = {
    "arithmetic": lambda af, _g: af.sum_assured / 50_000 * PER_PERIOD,
    "when_then": lambda af, _g: (
        when(af.attained_age > 40).then(PER_PERIOD).otherwise(0.001)
    ),
    "clocked": lambda af, g: (
        af.sum_assured / 50_000 * PER_PERIOD + 0.0 * g.time_in("disabled")
    ),
}


@pytest.mark.parametrize("form", list(LISTS_IN_A_RATE))
def test_a_list_written_into_a_rate_is_refused_naming_the_edge(
    af: ActuarialFrame, form: str
) -> None:
    """The frame lines a column up with each policy's periods; a list, with none."""
    g = StateGraph("ip", states=STATES)
    g.clock("disabled")
    src = "disabled" if form == "clocked" else "active"
    with pytest.raises(ValidationError) as caught:
        g.probability(src, "dead", LISTS_IN_A_RATE[form](af, g))
    message = str(caught.value)
    assert f"the rate on the edge '{src}' -> 'dead'" in message, message
    assert "af.q = af.load * [...]" in message, message
    assert "__" not in message, message
    assert g.edges == []


def test_a_set_of_members_in_a_rate_and_a_list_at_entry_are_taken(
    af: ActuarialFrame,
) -> None:
    """A set's members, a band's breakpoints: lists that are not a value per period.

    A list in a value at entry is read at the period the life enters, so it
    is taken there too.
    """
    g = StateGraph("ip", states=STATES)
    g.clock("disabled")
    smokers = when(af.attained_age.is_in([40, 45, 50])).then(0.002).otherwise(0.001)
    g.probability("active", "dead", smokers)
    g.at_entry("disabled", af.sum_assured * PER_PERIOD, name="cover_at_claim")
    assert len(g.edges) == 1


# --- raw Polars in a tree ------------------------------------------------------

# A table read inside a raw Polars expression: a condition, a floor, and a read
# keyed on a raw column with a Polars method chained on it.
HIDDEN_READS = {
    "polars_when": lambda af, qx: (
        pl.when(pl.col("sum_assured") > 60_000)
        .then(qx.lookup(age=af.attained_age))
        .otherwise(0.0)
    ),
    "polars_floor": lambda af, qx: pl.max_horizontal(
        qx.lookup(age=af.attained_age), pl.lit(0.0005)
    ),
    "raw_key_rounded": lambda _af, qx: qx.lookup(age=pl.col("attained_age")).round(5),
}


@pytest.mark.parametrize("form", list(HIDDEN_READS))
def test_a_table_read_hidden_in_raw_polars_is_refused_by_name(
    af: ActuarialFrame, tables: dict[str, Table], form: str
) -> None:
    """Polars' text for the expression names neither the table nor its version."""
    g = StateGraph("ip", states=STATES)
    with pytest.raises(ValidationError) as caught:
        g.probability("active", "dead", HIDDEN_READS[form](af, tables["qx"]))
    message = str(caught.value)
    assert message.startswith("the rate on the edge 'active' -> 'dead' reads lookup()")
    assert "the assumption table 'stategraph_test_qx'" in message
    assert "when() from gaspatchio rather than pl.when()" in message
    assert "store the read as a column of the frame first" in message
    assert g.edges == []


def test_a_table_read_hidden_in_a_raw_polars_amount_is_refused(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    g = StateGraph("ip", states=STATES)
    with pytest.raises(ValidationError) as caught:
        g.pays(
            HIDDEN_READS["polars_when"](af, tables["qx"]),
            on=("active", "dead"),
            name="death_benefit",
        )
    assert "the assumption table 'stategraph_test_qx'" in str(caught.value)
    assert g.payments == []


def test_a_raw_polars_amount_is_accepted() -> None:
    """An amount multiplies the stream outside the product and its fingerprint."""
    g = StateGraph("ip", states=STATES)
    g.pays(
        pl.col("monthly_benefit") * 1.05,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
    )
    assert [payment.name for payment in g.payments] == ["benefit"]


def test_a_raw_polars_value_at_entry_or_pattern_is_refused(af: ActuarialFrame) -> None:
    g = StateGraph("ip", states=STATES)
    g.clock("disabled")
    with pytest.raises(ValidationError) as caught:
        g.at_entry("disabled", pl.col("attained_age"), name="age_at_claim")
    message = str(caught.value)
    assert "the value at entry 'age_at_claim' holds a raw polars expression" in message
    assert "af.attained_age" in message
    assert g.entries == {}
    with pytest.raises(
        ValidationError,
        match=re.escape(
            "the pattern of g.pays(on=('active', 'dead')) holds a raw polars"
        ),
    ):
        g.pays(
            af.sum_assured,
            on=("active", "dead"),
            name="death_benefit",
            pattern=pl.col("attained_age") < 60,
        )
    with pytest.raises(
        ValidationError,
        match=re.escape(
            "the pattern of g.collects(while_in='active') holds a raw polars"
        ),
    ):
        g.collects(
            af.monthly_premium,
            while_in="active",
            timing="beginning_of_period",
            name="premium",
            pattern=pl.lit(1.0),
        )
    assert g.payments == []


def test_clock_twice_on_one_state_is_refused() -> None:
    g = StateGraph("ip", states=STATES)
    g.clock("disabled")
    with pytest.raises(ValidationError, match="already has a clock"):
        g.clock("disabled", ultimate_after=24)


@pytest.mark.parametrize("ultimate_after", [0, -3])
def test_ultimate_after_below_one_is_refused(ultimate_after: int) -> None:
    g = StateGraph("ip", states=STATES)
    with pytest.raises(ValidationError) as caught:
        g.clock("disabled", ultimate_after=ultimate_after)
    message = str(caught.value)
    assert "drop g.clock('disabled')" in message
    assert "positive" in message
    assert g.clocks == {}


@pytest.mark.parametrize("ultimate_after", [2**63 - 1, 2**63, 10**30])
def test_ultimate_after_past_every_count_of_periods_is_refused(
    ultimate_after: int,
) -> None:
    g = StateGraph("ip", states=STATES)
    with pytest.raises(ValidationError) as caught:
        g.clock("disabled", ultimate_after=ultimate_after)
    message = str(caught.value)
    assert message.startswith(
        f"g.clock('disabled', ultimate_after={ultimate_after}): ultimate_after=K "
        f"pools every life K or more periods into 'disabled' on one rung, and "
        f"K = {ultimate_after} is past every count of periods the fold holds: it "
        f"counts the periods past the rung from K + 1, and the largest whole "
        f"number it holds is 9,223,372,036,854,775,807. No projection runs that "
        f"many periods, so no life would reach the rung: write "
        f"g.clock('disabled', ultimate_after=None) for the full grid, which "
        f"values the same, or give K as the period from which the rates and "
        f"payments stop depending on the periods in 'disabled'."
    ), message
    assert g.clocks == {}


def test_the_largest_pool_the_fold_holds_is_taken() -> None:
    g = StateGraph("ip", states=STATES)
    g.clock("disabled", ultimate_after=2**63 - 2)
    assert g.clocks == {"disabled": 2**63 - 2}


@pytest.mark.parametrize("ultimate_after", [2.5, True])
def test_ultimate_after_must_be_a_whole_number_of_periods(
    ultimate_after: object,
) -> None:
    g = StateGraph("ip", states=STATES)
    with pytest.raises(ValidationError, match="whole number"):
        g.clock("disabled", ultimate_after=ultimate_after)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("states", "fragment"),
    [
        ([], "at least two states"),
        (["active"], "at least two states"),
        (["active", "dead", "active"], "more than once"),
        (["active", "*"], "'*'"),
        ("active", "a list of state names"),
    ],
)
def test_state_list_must_name_distinct_states(states: object, fragment: str) -> None:
    with pytest.raises(ValidationError, match=re.escape(fragment)):
        StateGraph("ip", states=states)  # type: ignore[arg-type]


# --- payments --------------------------------------------------------------------


def test_a_payment_needs_a_name(af: ActuarialFrame) -> None:
    g = StateGraph("ip", states=STATES)
    with pytest.raises(ValidationError, match="needs name=") as caught:
        g.pays(af.monthly_benefit, while_in="disabled", timing="end_of_period")
    assert "name='benefit'" in str(caught.value)
    assert g.payments == []


def test_payment_while_in_a_state_needs_timing(af: ActuarialFrame) -> None:
    g = StateGraph("ip", states=STATES)
    with pytest.raises(ValidationError) as caught:
        g.pays(af.monthly_benefit, while_in="disabled", name="benefit")
    message = str(caught.value)
    assert "timing=" in message
    assert "'beginning_of_period'" in message
    assert "'end_of_period'" in message


def test_the_missing_timing_refusal_reads_true_for_a_payment_collected(
    af: ActuarialFrame,
) -> None:
    g = StateGraph("ip", states=STATES)
    with pytest.raises(ValidationError) as caught:
        g.collects(af.monthly_premium, while_in="active", name="premium")
    message = str(caught.value)
    assert message.startswith("g.collects(while_in='active') needs timing=")
    assert "pays" not in message
    assert "the payment is made at the start of each period" in message


def test_payment_timing_must_be_one_of_the_two_conventions(af: ActuarialFrame) -> None:
    g = StateGraph("ip", states=STATES)
    with pytest.raises(ValidationError, match="'beginning_of_period'"):
        g.pays(
            af.monthly_benefit, while_in="disabled", timing="in_arrears", name="benefit"
        )


def test_payment_needs_exactly_one_of_while_in_and_on(af: ActuarialFrame) -> None:
    g = StateGraph("ip", states=STATES)
    with pytest.raises(ValidationError, match="while_in="):
        g.pays(af.monthly_benefit, timing="end_of_period", name="benefit")
    with pytest.raises(ValidationError, match="not both"):
        g.pays(
            af.monthly_benefit,
            while_in="disabled",
            on=("active", "disabled"),
            timing="end_of_period",
            name="benefit",
        )


def test_transition_payment_is_made_at_the_end_of_the_period(
    af: ActuarialFrame,
) -> None:
    g = StateGraph("ip", states=STATES)
    with pytest.raises(ValidationError, match="end of the period"):
        g.pays(
            af.sum_assured,
            on=("active", "dead"),
            timing="beginning_of_period",
            name="death_benefit",
        )
    g.pays(af.sum_assured, on=("active", "dead"), name="death_benefit")
    g.pays(af.sum_assured, on=["active", "dead"], timing="end_of_period", name="extra")
    assert [p.on for p in g.payments] == [("active", "dead"), ("active", "dead")]
    assert [p.timing for p in g.payments] == ["end_of_period", "end_of_period"]
    assert [p.while_in for p in g.payments] == [None, None]


def test_collects_is_a_payment_with_the_sign_reversed(af: ActuarialFrame) -> None:
    g = StateGraph("ip", states=STATES)
    g.pays(af.monthly_benefit, while_in="disabled", timing="end_of_period", name="b")
    g.collects(
        af.monthly_premium, while_in="active", timing="beginning_of_period", name="p"
    )
    assert [p.sign for p in g.payments] == [1, -1]


def test_payment_name_used_twice_is_refused(af: ActuarialFrame) -> None:
    g = StateGraph("ip", states=STATES)
    g.pays(af.monthly_benefit, while_in="disabled", timing="end_of_period", name="b")
    with pytest.raises(ValidationError, match="already used"):
        g.pays(af.sum_assured, on=("active", "dead"), name="b")


def test_payment_amount_cannot_read_months_in_state(af: ActuarialFrame) -> None:
    g = StateGraph("ip", states=STATES)
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    with pytest.raises(ValidationError, match="pattern="):
        g.pays(
            af.monthly_benefit * (on_claim < 24),
            while_in="disabled",
            timing="end_of_period",
            name="benefit",
        )


def test_payment_pattern_reads_only_its_own_state(af: ActuarialFrame) -> None:
    g = StateGraph("ip", states=STATES)
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    waiting = when(on_claim >= 3).then(1.0).otherwise(0.0)
    with pytest.raises(ValidationError, match="only in the edges out of 'disabled'"):
        g.collects(
            af.monthly_premium,
            while_in="active",
            timing="beginning_of_period",
            name="premium",
            pattern=waiting,
        )
    g.pays(
        af.monthly_benefit,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
        pattern=waiting,
    )
    assert len(g.payments) == 1


@pytest.mark.parametrize(
    "move", [("disabled", "active"), ("active", "disabled"), ("*", "dead")]
)
def test_a_payment_on_a_move_cannot_read_the_months_in_a_state(
    af: ActuarialFrame, move: tuple[str, str]
) -> None:
    """A payment on a move takes one value per period, even out of 'disabled'."""
    g = StateGraph("ip", states=STATES)
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    early = when(on_claim < 6).then(1.0).otherwise(0.0)
    with pytest.raises(ValidationError, match="one value per period") as caught:
        g.pays(af.sum_assured, on=move, name="early", pattern=early)
    assert "g.time_in('disabled')" in str(caught.value)
    by_age = when(af.attained_age < 60).then(1.0).otherwise(0.0)
    g.pays(af.sum_assured, on=move, name="by_age", pattern=by_age)
    assert len(g.payments) == 1


# --- whole-graph checks in validate() -------------------------------------------


def test_a_graph_with_no_moves_is_refused_by_validate() -> None:
    g = StateGraph("ip", states=STATES)
    with pytest.raises(ValidationError, match="declares no moves") as caught:
        g.validate()
    assert "g.probability(src, dst, rate)" in str(caught.value)


def test_clock_on_an_absorbing_state_is_refused_by_validate() -> None:
    g = two_exit_graph()
    g.clock("dead")
    with pytest.raises(ValidationError, match="absorbing") as caught:
        g.validate()
    assert "g.clock('dead')" in str(caught.value)


def test_payment_while_in_an_absorbing_state_is_refused_by_validate(
    af: ActuarialFrame,
) -> None:
    g = two_exit_graph()
    g.pays(af.sum_assured, while_in="dead", timing="end_of_period", name="b")
    with pytest.raises(ValidationError) as caught:
        g.validate()
    message = str(caught.value)
    assert "absorbing" in message
    assert "transition payment" in message


def _employed_dead_sheet() -> StateGraph:
    """Return a sheet whose living state is not called 'active'."""
    g = StateGraph("sheet", states=["employed", "dead"])
    g.probability("employed", "dead", 0.01)
    return g


def test_each_move_the_payment_refusal_names_validates(af: ActuarialFrame) -> None:
    """The refusal's moves name states the graph has, so either one runs.

    It always offered on=('active', <state>), which a sheet whose living
    state is 'employed' then refused as an unknown state.
    """
    g = _employed_dead_sheet()
    g.pays(af.sum_assured, while_in="dead", timing="end_of_period", name="b")
    with pytest.raises(ValidationError) as caught:
        g.validate()
    moves = re.findall(r"on=\('([^']*)', '([^']*)'\)", str(caught.value))
    assert moves == [("*", "dead"), ("employed", "dead")]
    for move in moves:
        followed = _employed_dead_sheet()
        followed.pays(af.sum_assured, on=move, name="b")
        followed.validate()


def test_a_payment_in_a_state_no_move_enters_says_to_declare_one(
    af: ActuarialFrame,
) -> None:
    """With no edge into the state, on=('*', state) would be refused too."""
    g = StateGraph("sheet", states=["employed", "retired", "dead"])
    g.probability("employed", "retired", 0.01)
    g.pays(af.sum_assured, while_in="dead", timing="end_of_period", name="b")
    with pytest.raises(ValidationError) as caught:
        g.validate()
    message = str(caught.value)
    assert "no edge enters 'dead'" in message
    assert "g.probability(src, 'dead', ...)" in message


def test_a_state_no_life_ever_leaves_for_good_is_accepted() -> None:
    """A finite projection of a recurrent pair is well defined; 'dead' unreached."""
    g = StateGraph("loop", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", 0.01)
    g.probability("disabled", "active", 0.2)
    g.validate()
    assert g.is_absorbing("dead")
    assert not g.is_absorbing("active")


def test_wildcard_transition_payment_needs_an_edge_into_its_target(
    af: ActuarialFrame,
) -> None:
    death_cover = StateGraph("ip", states=STATES)
    death_cover.probability("active", "dead", 0.001)
    death_cover.probability("active", "lapsed", 0.01)
    death_cover.probability("disabled", "dead", 0.02)
    death_cover.pays(af.sum_assured, on=("*", "dead"), name="death_benefit")
    death_cover.validate()

    no_lapse_edge = StateGraph("ip", states=STATES)
    no_lapse_edge.probability("active", "dead", 0.001)
    no_lapse_edge.probability("disabled", "dead", 0.02)
    no_lapse_edge.probability("active", "disabled", 0.01)
    no_lapse_edge.pays(af.sum_assured, on=("*", "lapsed"), name="surrender")
    with pytest.raises(ValidationError, match="no edge enters 'lapsed'"):
        no_lapse_edge.validate()


def test_wildcard_target_must_be_a_declared_state(af: ActuarialFrame) -> None:
    g = StateGraph("ip", states=STATES)
    with pytest.raises(ValidationError, match="unknown state 'daed'"):
        g.pays(af.sum_assured, on=("*", "daed"), name="death_benefit")


def test_transition_payment_needs_its_edge_declared(af: ActuarialFrame) -> None:
    g = two_exit_graph()
    g.pays(af.sum_assured, on=("disabled", "active"), name="recovery_bonus")
    with pytest.raises(ValidationError, match="no edge"):
        g.validate()


@pytest.mark.parametrize(
    "written",
    [
        lambda af: af.sum_assured * np.array([0.0001, 0.0002]),
        lambda af: af.sum_assured * [np.float64(0.0001), np.float64(0.0002)],
    ],
    ids=["a numpy array", "a list of numpy numbers"],
)
def test_numbers_written_into_a_rate_as_an_array_are_refused_as_the_list_they_are(
    af: ActuarialFrame, written: object
) -> None:
    """A numpy array is a list of numbers, not a raw Polars expression.

    Refused as the list it is, with the move a list has, its numbers shown
    as the model wrote them.
    """
    g = StateGraph("ip", states=STATES)
    with pytest.raises(ValidationError) as caught:
        g.probability("active", "dead", written(af))  # type: ignore[operator]
    message = str(caught.value)
    assert (
        "the rate on the edge 'active' -> 'dead' reads a list written into it, "
        "[0.0001, 0.0002], as a value per period"
    ) in message, message
    assert "af.q = af.load * [...]" in message, message
    assert "raw polars" not in message, message
    assert "np.float64" not in message, message


def test_a_string_that_is_no_identifier_is_spelled_as_the_frame_reads_it() -> None:
    g = StateGraph("ip", states=STATES)
    with pytest.raises(ValidationError) as caught:
        g.probability("active", "dead", "55")  # type: ignore[arg-type]
    message = str(caught.value)
    assert "Pass the column itself, af['55']." in message, message
    assert "af.55" not in message, message
