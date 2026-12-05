# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A tree on a clocked state's grid uses only operations that act on one value.

The rates out of a clocked state, and the patterns of the payments made while
in one, are evaluated cell by cell on that state's months-in-state grid
(section 17), whether or not they read the clock. An operation that reads
another value -- the previous period, a running total, a policy's mean --
has no single meaning there, so the declaration refuses it, naming the
operation, the move or payment, and the column to build first. Operand
order, which the prototype had to police, no longer matters: a tree has no
shape to get wrong. The rule is the one ``gspio audit validate`` holds a document
to, and the last test checks that the two agree. A raw Polars expression is
refused in a rate out of any state, clocked or not, before the grid is
consulted: the product's fingerprint could not tell two of them apart.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when
from gaspatchio._semantic.ir import AtEntry, TimeIn, cell_leaves
from gaspatchio.assumptions import Table
from gaspatchio.errors.validation import ValidationError
from gaspatchio.frame.graph.op_json import op_node_to_json
from gaspatchio.frame.graph.validate import _state_graph_findings
from gaspatchio.frame.lowering.ingress import to_node
from gaspatchio.multistate import StateGraph

if TYPE_CHECKING:
    from collections.abc import Callable

    from gaspatchio._semantic.ir import OpNode

type Rate = Callable[[ActuarialFrame, Any], Any]

CLAIM_STATES = ["active", "disabled", "dead", "off_claim"]

# A loading that reads the neighbouring period, written with gaspatchio.
ACROSS_CELLS: dict[str, Rate] = {
    "previous_period": lambda af, ctr: (
        ctr * af.load.projection.previous_period(fill_value=1.0)
    ),
}

# Loadings that read a neighbouring period or the whole set of policies,
# written in raw Polars.
RAW_POLARS: dict[str, Rate] = {
    "polars_shift": lambda _af, ctr: ctr * pl.col("load").shift(1, fill_value=1.0),
    "polars_mean": lambda _af, ctr: ctr * (pl.col("load") / pl.col("load").mean()),
}

# Termination written with the frame's columns on either side of the clocked
# read, which the prototype refused because its markers met per-period lists.
ANY_OPERAND_ORDER: dict[str, Rate] = {
    "sex_differentiated": lambda af, ctr: (
        when(af.sex == "F").then(ctr * 0.9).otherwise(ctr)
    ),
    "policy_factor_first": lambda af, ctr: af.ctr_load * ctr,
    "period_factor_first": lambda af, ctr: af.load_by_month * ctr,
}


@pytest.fixture(scope="module")
def tables() -> dict[str, Table]:
    def by_age(name: str, rate: float) -> Table:
        return Table(
            name=name,
            source=pl.DataFrame({"age": [40, 41], "rate": [rate, rate * 1.1]}),
            dimensions={"age": "age"},
            value="rate",
        )

    return {
        "ix": by_age("stategraph_grid_test_ix", 0.002),
        "qx": by_age("stategraph_grid_test_qx", 0.001),
        "select": Table(
            name="stategraph_grid_test_select",
            source=pl.DataFrame(
                {
                    "age_at_claim": [40, 40, 41, 41],
                    "claim_month": [0, 1, 0, 1],
                    "ctr": [0.2, 0.15, 0.22, 0.17],
                }
            ),
            dimensions={"age_at_claim": "age_at_claim", "claim_month": "claim_month"},
            value="ctr",
        ),
    }


@pytest.fixture
def af() -> ActuarialFrame:
    frame = ActuarialFrame(
        pl.DataFrame(
            {
                "attained_age": [40, 41],
                "load": [1.0, 1.2],
                "sex": ["F", "M"],
                "ctr_load": [1.0, 1.25],
                "monthly_benefit": [5000.0, 3000.0],
            }
        )
    )
    frame.load_by_month = frame.attained_age * 0.0 + 1.1
    return frame


def termination(g: StateGraph, af: ActuarialFrame, tables: dict[str, Table]) -> Any:  # noqa: ANN401 -- a rate, as the model writes it
    """Return the select termination rate, by age at claim and months on claim."""
    age_at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    return tables["select"].lookup(
        age_at_claim=age_at_claim, claim_month=g.time_in("disabled").clip(0, 1)
    )


def claim_graph(af: ActuarialFrame, tables: dict[str, Table], rate: Rate) -> StateGraph:
    """Income protection without lapses, its termination written by ``rate``."""
    g = StateGraph("ip", states=CLAIM_STATES)
    g.clock("disabled")
    ctr = termination(g, af, tables)
    g.probability("active", "disabled", tables["ix"].lookup(age=af.attained_age))
    g.probability("active", "dead", tables["qx"].lookup(age=af.attained_age))
    g.probability("disabled", "off_claim", rate(af, ctr))
    return g


@pytest.mark.parametrize("form", list(ACROSS_CELLS))
def test_a_rate_on_the_grid_that_reads_another_value_is_refused(
    af: ActuarialFrame, tables: dict[str, Table], form: str
) -> None:
    with pytest.raises(ValidationError) as caught:
        claim_graph(af, tables, ACROSS_CELLS[form])
    message = str(caught.value)
    assert "the rate on the edge 'disabled' -> 'off_claim'" in message
    assert "periods-in-state grid of 'disabled'" in message
    assert "Build that part as a column of the frame first, from af.load" in message


def test_the_refusal_names_the_operation(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    with pytest.raises(
        ValidationError,
        match=re.escape(
            "uses 'projection.previous_period', which section 11.1 does not mark "
            "as acting on one value"
        ),
    ):
        claim_graph(af, tables, ACROSS_CELLS["previous_period"])
    with pytest.raises(ValidationError, match="holds a raw polars expression"):
        claim_graph(af, tables, RAW_POLARS["polars_shift"])


type Fold = Callable[[StateGraph, ActuarialFrame, dict[str, Table]], Any]

# A running product or total of a value read off the grid itself: the
# termination read keyed on the clock alone, the same read keyed on a frame
# column too, and the months in the state.
FOLDS_ON_THE_GRID: dict[str, tuple[str, Fold]] = {
    "clocked_read": (
        "cum_prod",
        lambda g, af, tables: termination(g, af, tables).cum_prod(),
    ),
    "framed_read": (
        "cum_prod",
        lambda g, af, tables: (
            tables["select"]
            .lookup(
                age_at_claim=af.attained_age,
                claim_month=g.time_in("disabled").clip(0, 1),
            )
            .cum_prod()
        ),
    ),
    "months_in_state": (
        "cum_sum",
        lambda g, _af, _tables: g.time_in("disabled").cum_sum(),
    ),
}


@pytest.mark.parametrize("form", list(FOLDS_ON_THE_GRID))
def test_a_fold_of_a_value_on_the_grid_is_refused_by_name(
    af: ActuarialFrame, tables: dict[str, Table], form: str
) -> None:
    """The fold is named by the grid's refusal, never a ``TypeError``.

    A fold along a policy's periods asks its receiver's shape first, and a
    tree reading the clock has none to give: it has a value only cell by
    cell on the grid.
    """
    operation, fold = FOLDS_ON_THE_GRID[form]
    g = StateGraph("ip", states=CLAIM_STATES)
    g.clock("disabled")
    with pytest.raises(ValidationError) as caught:
        g.probability("disabled", "off_claim", fold(g, af, tables))
    message = str(caught.value)
    assert f"uses {operation!r}, which section 11.1 does not mark" in message
    assert "the rate on the edge 'disabled' -> 'off_claim'" in message


@pytest.mark.parametrize("form", list(ACROSS_CELLS))
def test_the_same_rate_out_of_an_unclocked_state_is_accepted(
    af: ActuarialFrame, form: str
) -> None:
    """Per projection period, an operation reading another period means what it says."""
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.probability("active", "dead", ACROSS_CELLS[form](af, 0.001))
    assert len(g.edges) == 1


@pytest.mark.parametrize("clocked", [True, False], ids=["clocked", "unclocked"])
@pytest.mark.parametrize("form", list(RAW_POLARS))
def test_a_raw_polars_rate_is_refused_out_of_any_state(
    af: ActuarialFrame, form: str, *, clocked: bool
) -> None:
    """The fingerprint identifies every rate, and Polars' display of one cannot.

    Out of a state with no clock the loading means what it says period by
    period, and it is still refused: Polars' text for it can drop its
    arguments, so two different products would share one fingerprint.
    """
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    if clocked:
        g.clock("disabled")
    with pytest.raises(ValidationError) as caught:
        g.probability("disabled", "dead", RAW_POLARS[form](af, 0.02))
    message = str(caught.value)
    assert "the rate on the edge 'disabled' -> 'dead' holds a raw polars" in message
    assert "fingerprint" in message
    assert "as a column of the frame first, from af.load" in message
    assert g.edges == []


@pytest.mark.parametrize("form", list(ANY_OPERAND_ORDER))
def test_a_rate_on_the_grid_may_put_its_operands_in_any_order(
    af: ActuarialFrame, tables: dict[str, Table], form: str
) -> None:
    g = claim_graph(af, tables, ANY_OPERAND_ORDER[form])
    (ended,) = [edge for edge in g.edges if edge.src == "disabled"]
    assert cell_leaves(ended.rate) == (AtEntry("age_at_claim"), TimeIn("disabled"))


def test_a_pattern_paid_while_in_a_clocked_state_is_held_to_the_grid(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    g = claim_graph(af, tables, lambda _af, ctr: ctr)
    lagged = af.load.projection.previous_period(fill_value=1.0)
    with pytest.raises(
        ValidationError, match=re.escape("the pattern of g.pays(while_in='disabled')")
    ) as caught:
        g.pays(
            af.monthly_benefit,
            while_in="disabled",
            timing="end_of_period",
            name="benefit",
            pattern=lagged,
        )
    assert "uses 'projection.previous_period'" in str(caught.value)
    g.pays(
        af.monthly_benefit, on=("disabled", "off_claim"), name="lump", pattern=lagged
    )
    assert [payment.name for payment in g.payments] == ["lump"]


def test_clocking_a_state_holds_its_earlier_rates_to_the_grid(
    af: ActuarialFrame,
) -> None:
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.probability(
        "disabled", "dead", 0.02 * af.load.projection.previous_period(fill_value=1.0)
    )
    with pytest.raises(
        ValidationError, match="the rate on the edge 'disabled' -> 'dead'"
    ) as caught:
        g.clock("disabled")
    assert "uses 'projection.previous_period'" in str(caught.value)
    assert g.clocks == {}


def test_clocking_a_state_holds_its_earlier_patterns_to_the_grid(
    af: ActuarialFrame,
) -> None:
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.probability("disabled", "dead", 0.02)
    g.pays(
        af.monthly_benefit,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
        pattern=af.load.projection.previous_period(fill_value=1.0),
    )
    with pytest.raises(
        ValidationError, match=re.escape("the pattern of g.pays(while_in='disabled')")
    ):
        g.clock("disabled")
    assert g.clocks == {}


def _validator_findings(tree: OpNode) -> list[str]:
    """Return what ``audit validate`` finds in ``tree`` as the termination rate."""
    payload = {
        "name": "ip",
        "states": CLAIM_STATES,
        "transitions": [
            {
                "from": "disabled",
                "to": "off_claim",
                "probability": op_node_to_json(tree),
            }
        ],
        "clocks": {"disabled": {"ultimate_after": None}},
        "entries": [
            {
                "state": "disabled",
                "name": "age_at_claim",
                "expr": {"op": "col", "name": "attained_age"},
            }
        ],
        "payments": [],
        "time_axis": {
            "periods": None,
            "frequency": "monthly",
            "intensity_basis": "annual",
        },
        "basis": [],
    }
    findings = _state_graph_findings(
        [{"id": "state_graph:test", "state_graph": payload}]
    )
    return [finding.message for finding in findings]


@pytest.mark.parametrize(
    ("form", "refused"),
    [
        *((form, True) for form in ACROSS_CELLS),
        *((form, True) for form in RAW_POLARS),
        *((form, False) for form in ANY_OPERAND_ORDER),
    ],
)
def test_the_declaration_and_the_validator_agree_on_what_the_grid_admits(
    af: ActuarialFrame, tables: dict[str, Table], form: str, *, refused: bool
) -> None:
    rate = {**ACROSS_CELLS, **RAW_POLARS, **ANY_OPERAND_ORDER}[form]
    g = StateGraph("ip", states=CLAIM_STATES)
    g.clock("disabled")
    ctr = termination(g, af, tables)
    assert bool(_validator_findings(to_node(rate(af, ctr)))) is refused
    if refused:
        with pytest.raises(ValidationError):
            g.probability("disabled", "off_claim", rate(af, ctr))
    else:
        g.probability("disabled", "off_claim", rate(af, ctr))
        assert len(g.edges) == 1
