# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Dump the kernel's own cases as data the JAX engine's fold is held to.

The engine's venv holds the core as a wheel, without its tests, so the cases
the fold must meet are written out here and committed:

    cd bindings/python && .venv/bin/python -m tests.multistate.dump_kernel_cases

Each case is one referee model laid out in the kernel's grid layout and folded
by the kernel: the keyword arguments, every positional input, and the whole
struct the kernel answers with. Edges go in the fingerprint's order and
payments in name order, the order the fold itself sends them in, because the
kernel's order is part of its arithmetic. ``payload`` is section 17's payload
of the product the case is built from, as an artifact writes it, or ``None``
for a case that is the kernel's alone. ``forces`` holds, for a case whose exits
are intensities, the rates before they were converted to the probabilities in
``row``, in the same cell layout. Every float is written by ``repr``, so it
reads back exactly.

One pooled case also sends its exit's rate past the rung, so the kernel's pool
check compares those cells with the rung and the fixture holds a case where it
did. Every other past-the-rung group is empty: no check is asked for.

The income protection cases are shortened to keep the file small enough to
commit: a full grid over ``T`` periods has ``T(T+1)/2`` cells per input.
"""

from __future__ import annotations

import dataclasses
import json
import random
from pathlib import Path
from typing import TYPE_CHECKING, Any

import polars as pl

from gaspatchio import ActuarialFrame
from gaspatchio._semantic.ir import BinOp, Col
from gaspatchio.assumptions import Table
from gaspatchio.frame.graph import GraphExporter
from gaspatchio.frame.lowering.cell_layout import first_periods
from gaspatchio.frame.lowering.polars import lower_polars
from gaspatchio.frame.lowering.state_graph_fold import _converted as _core_converted
from gaspatchio.multistate import StateGraph
from tests.multistate.ip_book import VALUATION, ip_tables, policies, projected
from tests.multistate.ip_models import ip_ref_model
from tests.multistate.occupancy_reads import read
from tests.multistate.referee import BOP, EOP, Edge, RefModel, Sojourn, Transition
from tests.multistate.test_dlr_declaration import declare
from tests.multistate.test_kernel import (
    Laid,
    _past_the_rung,
    fold_expr,
    frame,
    lay_out,
    three_state,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

FIXTURE = (
    Path(__file__).parents[4]
    / "engines"
    / "jax"
    / "tests"
    / "fixtures"
    / "state_graph_kernel_cases.json"
)

# The kernel's POOL_TOLERANCE: how far a rate past a pooled rung may lie from it.
POOL_TOLERANCE = 1e-15
MONTH_YEARS = 1.0 / 12.0
TOTAL_FORCE = "total_force"
RECOVERY_SHARE = 0.4
BENEFIT = 5000.0
# Issue ages of the income protection cases: the projection runs monthly to 65.
IP_AGE = 62
SHORT_AGE = 63
# ultimate_after on a policy whose horizon does not exceed it: no cell pools.
SHORT_K = 24
RANDOM_HORIZON = 60


@dataclasses.dataclass(frozen=True)
class _Case:
    """One dumped case: a model, where its life starts, and its product."""

    name: str
    model: RefModel
    given: str
    seed_d: int = 0
    payload: Callable[[], dict[str, Any]] | None = None
    forces: bool = False
    past_the_rung: Edge | None = None


def _sorted_edges(model: RefModel) -> RefModel:
    """Return ``model`` with its edges in the fingerprint's ``(src, dst)`` order."""
    return dataclasses.replace(model, edges=tuple(sorted(model.edges)))


def _in_payment_order(laid: Laid) -> Laid:
    """Return ``laid`` with its payments in name order, the kernel's order."""
    order = sorted(range(len(laid.payments)), key=laid.payments.__getitem__)
    row = dict(laid.row)
    for new, old in enumerate(order):
        row[f"pay_grid_{new}"] = laid.row[f"pay_grid_{old}"]
        row[f"pay_seed_{new}"] = laid.row[f"pay_seed_{old}"]
    payments = [laid.kwargs["payments"][old] for old in order]
    names = tuple(laid.payments[old] for old in order)
    return Laid(kwargs={**laid.kwargs, "payments": payments}, row=row, payments=names)


def _as_probabilities(
    forces: Mapping[str, list[float]], years: float
) -> dict[str, list[float]]:
    """Convert one state's exits on one input group, by the fold's own tree.

    The total is the state's forces added left to right in edge order, staged
    once in a column as the fold stages it, and each exit is the tree the fold
    converts it with, lowered the way the fold lowers it.
    """
    names = list(forces)
    total: Col | BinOp = Col(names[0])
    for name in names[1:]:
        total = BinOp("add", total, Col(name))
    laid = (
        pl.DataFrame(forces, schema=dict.fromkeys(names, pl.Float64))
        .with_columns(lower_polars(total).alias(TOTAL_FORCE))
        .select(
            lower_polars(_core_converted(years, Col(TOTAL_FORCE), Col(name))).alias(
                name
            )
            for name in names
        )
    )
    return {name: laid[name].to_list() for name in names}


def _forces_converted(
    laid: Laid, model: RefModel
) -> tuple[Laid, dict[str, list[float]]]:
    """Lay ``laid``'s rates as forces converted, and return the forces read.

    Every exit of ``model`` is an intensity. The forces keep the keys of the
    ``row`` fields they became, so one reads directly against the other.
    """
    row = dict(laid.row)
    forces: dict[str, list[float]] = {}
    for state in model.states:
        edges = [e for e, (src, _) in enumerate(model.edges) if src == state]
        for group in ("edge_grid", "edge_seed"):
            fields = {f"{group}_{e}": laid.row[f"{group}_{e}"] for e in edges}
            if not fields or not next(iter(fields.values())):
                continue
            forces.update(fields)
            row.update(_as_probabilities(fields, MONTH_YEARS))
    return Laid(kwargs=laid.kwargs, row=row, payments=laid.payments), forces


def _kernel_kwargs(model: RefModel, laid: Laid, given: str) -> dict[str, Any]:
    """Add what the kernel reads beside the graph: names and first periods."""
    first = first_periods(
        model.states, model.edges, given, seeded=given in model.clocks
    )
    return {
        **laid.kwargs,
        "state_names": list(model.states),
        "payment_names": list(laid.payments),
        "first_periods": [first[state] for state in model.states],
    }


def _past_rung_groups(kwargs: Mapping[str, Any]) -> dict[str, list[float]]:
    """Return the fold's four past-the-rung groups, each empty: no check is asked."""
    n_edges = len(kwargs["edges"])
    n_pay = len(kwargs["payments"])
    return {
        **{f"past_edge_grid_{e}": [] for e in range(n_edges)},
        **{f"past_edge_seed_{e}": [] for e in range(n_edges)},
        **{f"past_pay_grid_{p}": [] for p in range(n_pay)},
        **{f"past_pay_seed_{p}": [] for p in range(n_pay)},
    }


def fold_row(kwargs: Mapping[str, Any], row: dict[str, Any]) -> dict[str, Any]:
    """Fold one laid-out ``row`` with the kernel and return its struct.

    The exits' rates past a rung go to the pool check. It is the one past-the-rung
    group ``fold_expr`` sends, so a row populating another is refused here rather
    than folded as though it were empty.
    """
    unsent = [
        name
        for name, values in row.items()
        if name.startswith(("past_edge_seed_", "past_pay_")) and values
    ]
    assert not unsent, f"fold_expr cannot send {unsent}"
    past = {
        e: f"past_edge_grid_{e}"
        for e in range(len(kwargs["edges"]))
        if row[f"past_edge_grid_{e}"]
    }
    kernel = {name: kwargs[name] for name in kwargs if name != "pool_tolerance"}
    answer: dict[str, Any] = frame([row]).select(fold_expr(kernel, past=past))["out"][0]
    return answer


def _dumped(case: _Case) -> dict[str, Any]:
    """Lay ``case`` out, fold it with the kernel, and write down every part."""
    model = _sorted_edges(case.model)
    laid = _in_payment_order(lay_out(model, case.given, case.seed_d))
    forces: dict[str, list[float]] | None = None
    if case.forces:
        laid, forces = _forces_converted(laid, model)
    kwargs = _kernel_kwargs(model, laid, case.given)
    past = _past_rung_groups(kwargs)
    if case.past_the_rung is not None:
        edge = case.past_the_rung
        past[f"past_edge_grid_{model.edges.index(edge)}"] = _past_the_rung(
            model, edge, model.clocks[edge[0]], model.prob
        )
    row = {**laid.row, **past}
    dumped: dict[str, Any] = {
        "name": case.name,
        "kwargs": {**kwargs, "pool_tolerance": POOL_TOLERANCE},
        "row": row,
        "answer": fold_row(kwargs, row),
        "payload": None if case.payload is None else case.payload(),
    }
    if forces is not None:
        dumped["forces"] = forces
    return dumped


def _payload_of(af: ActuarialFrame, graph: StateGraph) -> dict[str, Any]:
    """Return section 17's payload of ``graph``, as an artifact writes it."""
    af.kernel_case_lives = read(af, graph, state=graph.states[0])
    document = json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )
    (node,) = [node for node in document["nodes"] if node["kind"] == "state_graph"]
    payload: dict[str, Any] = node["state_graph"]
    return payload


def _by_month(name: str, horizon: int, value: Callable[[int], float]) -> Table:
    """Return a table of ``value`` over the projection's months, keyed by month."""
    months = list(range(horizon + 1))
    return Table(
        name=name,
        source=pl.DataFrame(
            {
                "month": months,
                "value": [value(t) if t < horizon else 0.0 for t in months],
            }
        ),
        dimensions={"month": "month"},
        value="value",
    )


def _payload_of_referee(prefix: str, model: RefModel) -> dict[str, Any]:
    """Declare ``model``, an unclocked referee, and return its product's payload."""
    af = ActuarialFrame(
        pl.DataFrame({"term_months": [model.horizon], "unit": [1.0]})
    ).projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    g = StateGraph(prefix, states=list(model.states))
    for e, (src, dst) in enumerate(model.edges):
        rate = _by_month(
            f"kernel_cases_{prefix}_edge_{e}",
            model.horizon,
            lambda t, edge=(src, dst): model.prob(edge, t, None, None),
        )
        g.probability(src, dst, rate.lookup(month=af.month))
    for sojourn in model.sojourns:
        pattern = _by_month(
            f"kernel_cases_{prefix}_sojourn_{sojourn.name}",
            model.horizon,
            lambda t, paid=sojourn: paid.pattern(t, None, None),
        )
        g.pays(
            af.unit,
            while_in=sojourn.state,
            timing=sojourn.timing,
            name=sojourn.name,
            pattern=pattern.lookup(month=af.month),
        )
    for transition in model.transitions:
        pattern = _by_month(
            f"kernel_cases_{prefix}_transition_{transition.name}",
            model.horizon,
            lambda t, paid=transition: paid.pattern(t),
        )
        g.pays(
            af.unit,
            on=transition.edge,
            name=transition.name,
            pattern=pattern.lookup(month=af.month),
        )
    return _payload_of(af, g)


def _payload_of_ip(
    age: int,
    k: int | None,
    *,
    recovers: bool = False,
    intensities: bool = False,
) -> dict[str, Any]:
    """Declare the income protection product and return its payload."""
    af = projected(policies([age], recovery_share=[RECOVERY_SHARE]))
    g = declare(
        af,
        ip_tables("kernel_cases"),
        ultimate_after=k,
        recovers=recovers,
        pays_benefit=False,
        intensities=intensities,
    )
    g.pays(
        af.monthly_benefit,
        while_in="disabled",
        timing=BOP,
        name="benefit",
        pattern=BENEFIT,
    )
    return _payload_of(af, g)


def _varying_three_state(horizon: int, seed: int) -> RefModel:
    """Return the three-state product with rates and discount varying every period."""
    rng = random.Random(seed)  # noqa: S311 -- reproducible test data
    edges = (
        ("active", "disabled"),
        ("active", "dead"),
        ("disabled", "active"),
        ("disabled", "dead"),
    )
    rates = {(e, t): rng.uniform(0.0, 0.3) for e in edges for t in range(horizon)}
    v = [1.0 / (1.0 + rng.uniform(0.0, 0.01)) for _ in range(horizon)]
    return RefModel(
        states=("active", "disabled", "dead"),
        clocks={},
        edges=edges,
        prob=lambda e, t, _d, _et: rates[(e, t)],
        horizon=horizon,
        v=lambda t: v[t],
        sojourns=(
            Sojourn(
                "premium", "active", BOP, lambda t, _d, _et: -1200.0 * (1 + t / 100)
            ),
            Sojourn("annuity", "disabled", EOP, lambda t, _d, _et: 12000.0 + 7.3 * t),
        ),
        transitions=(
            Transition("death_a", ("active", "dead"), lambda t: 100000.0 + t),
            Transition("death_d", ("disabled", "dead"), lambda _t: 100000.0 / 3.0),
        ),
    )


def _a_stay_below_zero_on_no_lives() -> RefModel:
    """Return a clocked state whose exits leave a stay of -1e-17 on +0.0 lives.

    ``b`` is reached but never entered, so its lives are +0.0, and its exits
    are 1.0 and 1e-17: the stay is -1e-17 and the product with the lives is
    -0.0, which the kernel's add from +0.0 turns back into +0.0.
    """
    rates = {("a", "b"): 0.0, ("b", "c"): 1.0, ("b", "d"): 1e-17}
    return RefModel(
        states=("a", "b", "c", "d"),
        clocks={"b": None},
        edges=tuple(rates),
        prob=lambda e, _t, _d, _et: rates[e],
        horizon=4,
        v=lambda _t: 0.99,
        sojourns=(Sojourn("on_b", "b", EOP, lambda _t, _d, _et: 100.0),),
        transitions=(Transition("from_b", ("b", "c"), lambda _t: 10.0),),
    )


def _a_negative_zero_pattern() -> RefModel:
    """Return payments of -0.0 in a state and on a move."""
    return RefModel(
        states=("a", "b"),
        clocks={},
        edges=(("a", "b"),),
        prob=lambda _e, _t, _d, _et: 0.1,
        horizon=4,
        v=lambda _t: 0.99,
        sojourns=(
            Sojourn("zero_at_start", "a", BOP, lambda _t, _d, _et: -0.0),
            Sojourn("zero_at_end", "a", EOP, lambda _t, _d, _et: -0.0),
        ),
        transitions=(Transition("zero_on_move", ("a", "b"), lambda _t: -0.0),),
    )


def _ip(age: int, k: int | None, *, recovers: bool = False) -> RefModel:
    """Return the income protection referee model of the shortened cases."""
    share = RECOVERY_SHARE if recovers else None
    return ip_ref_model(age, BENEFIT, k, recovery_share=share)


def _cases() -> tuple[_Case, ...]:
    """Return every case, the signed-zero ones the kernel's alone."""
    three = three_state()
    varying = _varying_three_state(RANDOM_HORIZON, seed=7)

    def three_payload() -> dict[str, Any]:
        return _payload_of_referee("three_state", _sorted_edges(three))

    def varying_payload() -> dict[str, Any]:
        return _payload_of_referee("three_state_varying", _sorted_edges(varying))

    def ip_payload(
        k: int | None, *, recovers: bool = False, age: int = IP_AGE
    ) -> Callable[[], dict[str, Any]]:
        def payload() -> dict[str, Any]:
            return _payload_of_ip(age, k, recovers=recovers)

        return payload

    return (
        _Case("three_active", three, "active", payload=three_payload),
        _Case("three_disabled", three, "disabled", payload=three_payload),
        _Case("three_varying", varying, "active", payload=varying_payload),
        _Case("ip_full", _ip(IP_AGE, None), "active", payload=ip_payload(None)),
        _Case(
            "ip_k24",
            _ip(IP_AGE, 24),
            "active",
            payload=ip_payload(24),
            past_the_rung=("disabled", "off_claim"),
        ),
        _Case(
            "ip_recoveries_full",
            _ip(IP_AGE, None, recovers=True),
            "active",
            payload=ip_payload(None, recovers=True),
        ),
        _Case(
            "ip_recoveries_k24",
            _ip(IP_AGE, 24, recovers=True),
            "active",
            payload=ip_payload(24, recovers=True),
        ),
        _Case(
            "ip_seeded_full_d5",
            _ip(IP_AGE, None, recovers=True),
            "disabled",
            seed_d=5,
            payload=ip_payload(None, recovers=True),
        ),
        _Case(
            "ip_seeded_k24_d30_intensity",
            _ip(IP_AGE, 24, recovers=True),
            "disabled",
            seed_d=30,
            payload=lambda: _payload_of_ip(IP_AGE, 24, recovers=True, intensities=True),
            forces=True,
        ),
        _Case(
            "ip_short_k24_at_the_horizon",
            _ip(SHORT_AGE, SHORT_K),
            "active",
            payload=ip_payload(SHORT_K, age=SHORT_AGE),
        ),
        _Case("signed_zero_stay", _a_stay_below_zero_on_no_lives(), "a"),
        _Case("signed_zero_pattern", _a_negative_zero_pattern(), "a"),
    )


def dump() -> dict[str, Any]:
    """Fold every case with the kernel and return what the fixture holds."""
    return {"cases": [_dumped(case) for case in _cases()]}


def main() -> None:
    """Write the fixture beside the JAX engine's tests."""
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(json.dumps(dump(), separators=(",", ":")) + "\n", "utf-8")


if __name__ == "__main__":
    main()
