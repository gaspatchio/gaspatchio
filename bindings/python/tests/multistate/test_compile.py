# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Compiling a declared state graph: its product record and its fingerprint.

Compiling writes section 17's payload members the declaration fixes --
states, clocks, moves and their rates, values fixed on entry, payments --
every tree as the format's operation tree, and takes a fingerprint of the
product's logic. The example section 17 stands beside its schema is
declared here as a model would write it, over tables of this module's own,
and must mask to that example's own payload.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when
from gaspatchio._canonical import source_sha_of
from gaspatchio._semantic.ir import Lit
from gaspatchio._warning import GaspatchioWarning
from gaspatchio.assumptions import Table
from gaspatchio.errors.validation import ValidationError
from gaspatchio.multistate import StateGraph
from gaspatchio.multistate._compile import compile_product
from gaspatchio.multistate.graph import PaymentSpec
from tests.multistate.payloads import format_breaches, lookups, masked

_GOLDEN = Path(__file__).parents[1] / "graph" / "goldens" / "state_graph_example.json"

# The example's tables under names of this module's own, so that no other
# test reading a table by name meets these rows.
_RENAMED: dict[str, str] = {
    "di_incidence": "stategraph_compile_test_incidence",
    "di_occ_loading": "stategraph_compile_test_occ_loading",
    "di_mortality": "stategraph_compile_test_mortality",
    "di_recovery_select": "stategraph_compile_test_recovery_select",
    "di_recovery": "stategraph_compile_test_recovery",
}


def _table(name: str, keys: dict[str, list[Any]], rates: list[float]) -> Table:
    return Table(
        name=name,
        source=pl.DataFrame({**keys, "rate": rates}),
        dimensions={key: key for key in keys},
        value="rate",
    )


@pytest.fixture(scope="module")
def tables() -> dict[str, Table]:
    """Build the example's five bases, keyed by its own names, with this test's rows."""
    return {
        "di_incidence": _table(
            _RENAMED["di_incidence"], {"age": [40, 41]}, [0.002, 0.0022]
        ),
        "di_occ_loading": _table(
            _RENAMED["di_occ_loading"], {"occ_class": ["A", "B"]}, [1.0, 1.3]
        ),
        "di_mortality": _table(
            _RENAMED["di_mortality"],
            {"age": [40, 40, 41, 41], "sex": ["F", "M", "F", "M"]},
            [0.001, 0.0012, 0.0011, 0.0013],
        ),
        "di_recovery_select": _table(
            _RENAMED["di_recovery_select"],
            {"age_at_claim": [40, 40, 41, 41], "claim_month": [0, 1, 0, 1]},
            [0.6, 0.4, 0.58, 0.38],
        ),
        "di_recovery": _table(
            _RENAMED["di_recovery"], {"age": [40, 41]}, [0.02, 0.021]
        ),
    }


@pytest.fixture
def af() -> ActuarialFrame:
    return ActuarialFrame(
        pl.DataFrame(
            {
                "attained_age": [40, 41],
                "occ_class": ["A", "B"],
                "sex": ["F", "M"],
                "benefit_period_months": [24, 60],
                "monthly_benefit": [1000.0, 2500.0],
                "monthly_premium": [45.0, 80.0],
                "sum_assured": [50_000.0, 90_000.0],
            }
        )
    )


def declare_the_example(af: ActuarialFrame, tables: dict[str, Table]) -> StateGraph:
    """Section 17's example product, as a model declares it."""
    g = StateGraph("disability_income_3state", states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=None)
    on_claim = g.time_in("disabled")
    age_at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    mortality = tables["di_mortality"].lookup(age=af.attained_age, sex=af.sex)
    g.intensity(
        "active",
        "disabled",
        tables["di_incidence"].lookup(age=af.attained_age)
        * tables["di_occ_loading"].lookup(occ_class=af.occ_class),
    )
    g.intensity("active", "dead", mortality)
    g.intensity(
        "disabled",
        "active",
        when(on_claim < 3)
        .then(
            tables["di_recovery_select"].lookup(
                age_at_claim=age_at_claim, claim_month=on_claim.clip(0, 2)
            )
        )
        .otherwise(tables["di_recovery"].lookup(age=af.attained_age)),
    )
    g.intensity("disabled", "dead", mortality * 3.4)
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
    g.pays(af.sum_assured, on=("*", "dead"), name="death_benefit")
    return g


def two_exit_graph(name: str = "di") -> StateGraph:
    """Smallest graph that validates: active and disabled both exit to dead."""
    g = StateGraph(name, states=["active", "disabled", "dead"])
    g.probability("active", "disabled", 0.01)
    g.probability("active", "dead", 0.001)
    g.probability("disabled", "dead", 0.02)
    return g


def _the_example_s_payload() -> dict[str, Any]:
    document = json.loads(_GOLDEN.read_text("utf-8"))
    (node,) = [node for node in document["nodes"] if node["kind"] == "state_graph"]
    payload: dict[str, Any] = node["state_graph"]
    return payload


def _renamed(document: Any) -> Any:  # noqa: ANN401 -- any JSON value
    """Return ``document`` with each of the example's table names this module's."""
    if isinstance(document, list):
        return [_renamed(item) for item in document]
    if isinstance(document, dict):
        return {
            key: _RENAMED.get(value, value) if key == "table" else _renamed(value)
            for key, value in document.items()
        }
    return document


# --- the product ------------------------------------------------------------------


def test_compiling_writes_every_member_the_declaration_fixes_empty_ones_too() -> None:
    product = compile_product(two_exit_graph()).product
    assert list(product) == [
        "name",
        "states",
        "transitions",
        "clocks",
        "entries",
        "payments",
    ]
    assert (product["clocks"], product["entries"], product["payments"]) == ({}, [], [])
    # The moves are written in the fingerprint's order, by the states they
    # leave and enter, whatever order they were declared in.
    moves = [(move["from"], move["to"]) for move in product["transitions"]]
    assert moves == sorted(moves)
    assert {
        "from": "active",
        "to": "disabled",
        "probability": {"op": "lit", "value": 0.01},
    } in product["transitions"]
    assert format_breaches(product) == []


def test_compiling_validates_the_graph_first() -> None:
    g = StateGraph("loop", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", 0.01)
    g.probability("disabled", "active", 0.2)
    g.clock("dead")
    with pytest.raises(ValidationError, match="'dead' is absorbing"):
        compile_product(g)


def test_a_loop_no_life_leaves_compiles() -> None:
    """A recurrent pair is a product with an identity; 'dead' is never reached."""
    g = StateGraph("loop", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", 0.01)
    g.probability("disabled", "active", 0.2)
    compiled = compile_product(g)
    assert compiled.fingerprint.startswith("sha256:")
    assert format_breaches(compiled.product) == []


def test_a_compiled_product_is_a_payload_the_format_accepts(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    product = compile_product(declare_the_example(af, tables)).product
    assert format_breaches(product) == []


def test_declaring_the_example_s_product_compiles_to_its_payload(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """Two declarations of one product mask to one payload.

    This module's declaration and the one section 17's example was emitted
    from are written apart, over tables of their own rows, so what is compared
    is the masked payload: each table's identity is left out, and ``time_axis``
    and ``basis``, which the frame fixes. That the example is what this
    producer writes is ``tests/graph/test_state_graph_example.py``'s to hold.
    The members compare as published, so an example standing in any other
    order would fail here.
    """
    payload = _the_example_s_payload()
    declared = {
        key: value
        for key, value in payload.items()
        if key not in {"time_axis", "basis"}
    }
    compiled = compile_product(declare_the_example(af, tables)).product
    assert masked(compiled) == masked(_renamed(declared))


def test_each_lookup_in_the_product_names_its_table_s_own_version(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    compiled = compile_product(declare_the_example(af, tables)).product
    version = {table.name: table.fingerprint() for table in tables.values()}
    read = lookups(compiled)
    assert {attrs["table"] for attrs in read} == set(version)
    assert all(attrs["table_fingerprint"] == version[attrs["table"]] for attrs in read)


def test_a_wildcard_payment_is_made_on_every_move_into_its_target(
    af: ActuarialFrame,
) -> None:
    g = StateGraph("ip", states=["active", "disabled", "lapsed", "dead"])
    g.probability("disabled", "dead", 0.02)
    g.probability("active", "lapsed", 0.01)
    g.probability("active", "dead", 0.001)
    g.probability("active", "disabled", 0.01)
    g.pays(af.sum_assured, on=("*", "dead"), name="death_benefit")
    product = compile_product(g).product
    assert product["payments"] == [
        {
            "name": "death_benefit",
            "sign": 1,
            "on": [
                {"from": "active", "to": "dead"},
                {"from": "disabled", "to": "dead"},
            ],
            "timing": "end_of_period",
            "pattern": None,
        }
    ]
    # Both are written by the states each move leaves and enters, not in the
    # order the lines declared them.
    assert [(move["from"], move["to"]) for move in product["transitions"]] == [
        ("active", "dead"),
        ("active", "disabled"),
        ("active", "lapsed"),
        ("disabled", "dead"),
    ]


def test_a_payment_neither_in_a_state_nor_on_a_move_is_never_written() -> None:
    """A payment is made in a state or on a move; one with neither is a bug.

    ``g.payments`` is the graph's own list, so a model can append to it past
    the checks ``pays()`` makes. Compiling such a payment refuses it rather
    than writing it as made on no move at all.
    """
    g = two_exit_graph()
    g.payments.append(
        PaymentSpec(
            name="orphan",
            amount=Lit(1.0),
            sign=1,
            while_in=None,
            on=None,
            timing="end_of_period",
            pattern=None,
        )
    )
    with pytest.raises(RuntimeError, match="'orphan'"):
        compile_product(g)


# --- the fingerprint --------------------------------------------------------------


def test_identically_declared_products_share_a_fingerprint(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    first = declare_the_example(af, tables).fingerprint()
    assert first == declare_the_example(af, tables).fingerprint()
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", first)
    assert first == compile_product(declare_the_example(af, tables)).fingerprint


def test_changing_one_rate_moves_the_fingerprint() -> None:
    loaded = StateGraph("di", states=["active", "disabled", "dead"])
    loaded.probability("active", "disabled", 0.01)
    loaded.probability("active", "dead", 0.0015)
    loaded.probability("disabled", "dead", 0.02)
    assert loaded.fingerprint() != two_exit_graph().fingerprint()


def test_declaration_order_leaves_the_fingerprint_and_the_payload(
    af: ActuarialFrame,
) -> None:
    """Every list the product holds is reordered here: clocks, entries, moves.

    The two declarations differ in the order of their clocks, of their two
    values at entry, of their moves -- including the two into 'dead' that
    the death benefit on ('*', 'dead') is paid on -- and of their payments.
    Each compiles, on its own, to one payload: its members in the
    fingerprint's order. 'Waiting' is capitalised to tell that order from a
    case-folded one: by code point it stands before 'active', folded after
    'disabled'.
    """
    forward = StateGraph("di", states=["active", "Waiting", "disabled", "dead"])
    forward.clock("Waiting")
    forward.clock("active")
    forward.clock("disabled")
    forward.at_entry("disabled", af.attained_age, name="age_at_claim")
    forward.at_entry("disabled", af.monthly_benefit, name="benefit_at_claim")
    forward.probability("Waiting", "dead", 0.03)
    forward.probability("active", "Waiting", 0.005)
    forward.probability("active", "disabled", 0.01)
    forward.probability("active", "dead", 0.001)
    forward.probability("disabled", "dead", 0.02)
    forward.pays(
        af.monthly_benefit, while_in="disabled", timing="end_of_period", name="b"
    )
    forward.collects(
        af.monthly_premium, while_in="active", timing="beginning_of_period", name="p"
    )
    forward.pays(af.sum_assured, on=("*", "dead"), name="death_benefit")

    backward = StateGraph("di", states=["active", "Waiting", "disabled", "dead"])
    backward.clock("disabled")
    backward.clock("active")
    backward.clock("Waiting")
    backward.at_entry("disabled", af.monthly_benefit, name="benefit_at_claim")
    backward.at_entry("disabled", af.attained_age, name="age_at_claim")
    backward.pays(af.sum_assured, on=("*", "dead"), name="death_benefit")
    backward.collects(
        af.monthly_premium, while_in="active", timing="beginning_of_period", name="p"
    )
    backward.probability("disabled", "dead", 0.02)
    backward.pays(
        af.monthly_benefit, while_in="disabled", timing="end_of_period", name="b"
    )
    backward.probability("active", "dead", 0.001)
    backward.probability("active", "disabled", 0.01)
    backward.probability("active", "Waiting", 0.005)
    backward.probability("Waiting", "dead", 0.03)

    first, second = compile_product(forward), compile_product(backward)
    assert first.product == second.product
    assert list(first.product["clocks"]) == ["Waiting", "active", "disabled"]
    assert [(move["from"], move["to"]) for move in first.product["transitions"]] == [
        ("Waiting", "dead"),
        ("active", "Waiting"),
        ("active", "dead"),
        ("active", "disabled"),
        ("disabled", "dead"),
    ]
    assert [entry["name"] for entry in first.product["entries"]] == [
        "age_at_claim",
        "benefit_at_claim",
    ]
    assert [payment["name"] for payment in first.product["payments"]] == [
        "b",
        "death_benefit",
        "p",
    ]
    (moves,) = [p["on"] for p in first.product["payments"] if "on" in p]
    assert moves == [
        {"from": "Waiting", "to": "dead"},
        {"from": "active", "to": "dead"},
        {"from": "disabled", "to": "dead"},
    ]
    assert first.fingerprint == second.fingerprint


def test_a_clock_moves_the_fingerprint() -> None:
    plain = two_exit_graph()
    clocked = two_exit_graph()
    clocked.clock("disabled", ultimate_after=24)
    pooled_later = two_exit_graph()
    pooled_later.clock("disabled", ultimate_after=36)
    assert (
        len({plain.fingerprint(), clocked.fingerprint(), pooled_later.fingerprint()})
        == 3
    )


def _with_benefit(
    af: ActuarialFrame,
    *,
    timing: str = "end_of_period",
    name: str = "benefit",
    collected: bool = False,
) -> str:
    g = two_exit_graph()
    declare = g.collects if collected else g.pays
    declare(af.monthly_benefit, while_in="disabled", timing=timing, name=name)
    return g.fingerprint()


def test_a_payment_s_timing_sign_or_name_moves_the_fingerprint(
    af: ActuarialFrame,
) -> None:
    fingerprints = {
        _with_benefit(af),
        _with_benefit(af, timing="beginning_of_period"),
        _with_benefit(af, name="annuity"),
        _with_benefit(af, collected=True),
    }
    assert len(fingerprints) == 4


def test_a_payment_s_amount_leaves_the_fingerprint_and_the_payload(
    af: ActuarialFrame,
) -> None:
    """The amount multiplies the stream where the product is valued, outside it."""

    def declared(amount: Any) -> tuple[str, dict[str, Any]]:  # noqa: ANN401 -- an amount
        g = two_exit_graph()
        g.pays(amount, while_in="disabled", timing="end_of_period", name="benefit")
        compiled = compile_product(g)
        return compiled.fingerprint, compiled.product

    assert declared(af.monthly_benefit) == declared(af.sum_assured * 0.01)


def test_the_product_s_name_moves_the_fingerprint() -> None:
    assert two_exit_graph("di_v2").fingerprint() != two_exit_graph().fingerprint()


def test_a_table_re_sourced_under_one_name_keeps_the_fingerprint_and_moves_the_lookup(
    af: ActuarialFrame,
) -> None:
    """The fingerprint is logic; which version of a table a rate reads is data.

    A re-sourced base leaves the product's fingerprint where it was, and the
    lookup inside the product names the new version by the table's own
    fingerprint.
    """

    def declared(rate: float) -> tuple[str, str, str]:
        qx = _table(
            "stategraph_compile_test_qx_reloaded", {"age": [40, 41]}, [rate, rate * 1.1]
        )
        g = StateGraph("di", states=["active", "disabled", "dead"])
        g.probability("active", "disabled", 0.01)
        g.probability("active", "dead", qx.lookup(age=af.attained_age))
        g.probability("disabled", "dead", 0.02)
        compiled = compile_product(g)
        (attrs,) = lookups(compiled.product)
        return compiled.fingerprint, attrs["table_fingerprint"], qx.fingerprint()

    first = declared(0.001)
    with pytest.warns(GaspatchioWarning, match="re-registered with different data"):
        second = declared(0.002)
    assert first[0] == second[0]
    assert first[1] == first[2]
    assert second[1] == second[2]
    assert first[1] != second[1]


def test_the_fingerprint_is_sha256_over_the_product_s_canonical_form() -> None:
    """No path, install or address enters it: the whole form is written out here."""
    expected = source_sha_of(
        {
            "kind": "state_graph",
            "name": "di",
            "states": ["active", "disabled", "dead"],
            "intensity_basis": "annual",
            "clocks": {},
            "transitions": [
                {
                    "from": "active",
                    "to": "dead",
                    "probability": {"op": "lit", "value": 0.001},
                },
                {
                    "from": "active",
                    "to": "disabled",
                    "probability": {"op": "lit", "value": 0.01},
                },
                {
                    "from": "disabled",
                    "to": "dead",
                    "probability": {"op": "lit", "value": 0.02},
                },
            ],
            "entries": [],
            "payments": [],
        }
    )
    assert two_exit_graph().fingerprint() == expected
