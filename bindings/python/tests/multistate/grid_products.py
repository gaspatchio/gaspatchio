# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Six multi-state products, each read through every door, for the grid's tie-out.

Each product is a function of one model point's frame -- a one-row Polars
DataFrame -- that projects it, declares the product and assigns its answers,
returning ``(af, g, answers)``: the frame, the graph and, for each answer
column, what kind of answer it is. A grid needs one row, so a book is run one
model point at a time (``BOOKS[name]`` holds each product's book).

The products, all synthetic:

- ``ip_reserve``: income protection on three states, annual forces by attained
  age, sex and occupation; recovery select by age at claim for 24 months, the
  clock pooled at 24; a benefit after a waiting period, a premium and a lump
  sum on death. Valued from active and from claims already running.
- ``ip_reserve_full``: the same on monthly probabilities and a full clock.
- ``ip_low_force``: the same lines on forces no total of which reaches 0.01.
- ``di``: the ``ip_basis`` disability product, five states, select claim
  termination on the full grid.
- ``three``: healthy, sick, dead -- no clock, forces moving by period.
- ``pooled``: probabilities, a clock pooled at 12, a waiting-period pattern;
  valued from active and from claims already running, some past the rung.

The bases are kept as Python functions beside their tables (``ip_force``,
``ip_mortality``, ``ip_recovery_select``, ...) so an independent referee can
read the same numbers the tables were built from.
"""

from __future__ import annotations

import datetime
import random
from dataclasses import dataclass
from functools import cache
from typing import TYPE_CHECKING, Any, Literal

import polars as pl

from gaspatchio import ActuarialFrame, when
from gaspatchio.assumptions import Table
from gaspatchio.curves import Curve
from gaspatchio.multistate import StateGraph
from tests.multistate import ip_book

if TYPE_CHECKING:
    from collections.abc import Callable

VALUATION = datetime.date(2026, 1, 1)
RISING = Curve.from_zero_rates(
    tenors=[1.0, 5.0, 10.0, 30.0], rates=[0.03, 0.035, 0.04, 0.042]
)
AGES = list(range(20, 91))
CLAIM_MONTHS = list(range(24))
OCCUPATIONS = {"manual": 1.6, "professional": 0.8, "skilled": 1.0}
SEX_LOADING = {"F": 0.8, "M": 1.0}
IP_ULTIMATE_AFTER = 24
POOLED_ULTIMATE_AFTER = 12

Kind = Literal["occupancy", "cashflow", "held", "value0"]


@dataclass(frozen=True)
class Answer:
    """What an answer column is: its door, and the state it reads or starts in.

    ``state`` is the state an occupancy or held reserve sums over; ``given`` is
    the state the life starts in, which a value at the start is valued at.
    """

    kind: Kind
    state: str | None = None
    given: str = "active"


Product = tuple[ActuarialFrame, StateGraph, dict[str, Answer]]


# --- the income protection bases --------------------------------------------------


def ip_incidence(age: int) -> float:
    """Return the annual force of disablement at ``age``, before occupation."""
    return 0.004 * 1.05 ** (age - 20)


def ip_mortality(age: int, sex: str) -> float:
    """Return the annual force of mortality at ``age`` for ``sex``."""
    return SEX_LOADING[sex] * 0.0005 * 1.09 ** (age - 20)


def ip_recovery_select(age_at_claim: int, claim_month: int) -> float:
    """Return the select annual force of recovery."""
    return (1.4 - 0.008 * (age_at_claim - 20)) * 0.92**claim_month


def ip_recovery(age: int) -> float:
    """Return the ultimate annual force of recovery at attained ``age``."""
    return 0.30 * 0.985 ** (age - 20)


@cache
def ip_tables(prefix: str) -> dict[str, Table]:
    """Register the income protection bases as tables named ``<prefix>_<basis>``."""
    return {
        "incidence": Table(
            name=f"{prefix}_incidence",
            source=pl.DataFrame({"age": AGES, "rate": [ip_incidence(a) for a in AGES]}),
            dimensions={"age": "age"},
            value="rate",
        ),
        "occupation": Table(
            name=f"{prefix}_occupation",
            source=pl.DataFrame(
                {
                    "occ_class": list(OCCUPATIONS),
                    "rate": list(OCCUPATIONS.values()),
                }
            ),
            dimensions={"occ_class": "occ_class"},
            value="rate",
        ),
        "mortality": Table(
            name=f"{prefix}_mortality",
            source=pl.DataFrame(
                {
                    "age": [a for a in AGES for _ in SEX_LOADING],
                    "sex": list(SEX_LOADING) * len(AGES),
                    "rate": [ip_mortality(a, s) for a in AGES for s in SEX_LOADING],
                }
            ),
            dimensions={"age": "age", "sex": "sex"},
            value="rate",
        ),
        "recovery_select": Table(
            name=f"{prefix}_recovery_select",
            source=pl.DataFrame(
                {
                    "age_at_claim": [a for a in AGES for _ in CLAIM_MONTHS],
                    "claim_month": CLAIM_MONTHS * len(AGES),
                    "rate": [
                        ip_recovery_select(a, m) for a in AGES for m in CLAIM_MONTHS
                    ],
                }
            ),
            dimensions={"age_at_claim": "age_at_claim", "claim_month": "claim_month"},
            value="rate",
        ),
        "recovery": Table(
            name=f"{prefix}_recovery",
            source=pl.DataFrame({"age": AGES, "rate": [ip_recovery(a) for a in AGES]}),
            dimensions={"age": "age"},
            value="rate",
        ),
    }


# --- books ---------------------------------------------------------------------------

_IP_COLUMNS = (
    "policy_id",
    "issue_age",
    "sex",
    "occ_class",
    "term_months",
    "monthly_benefit",
    "monthly_premium",
    "sum_assured",
    "waiting_months",
    "valuation_rate",
    "months_on_claim",
    "age_at_claim",
)
# Horizons of 5, 15 and 25 years, waits of 0, 3 and 6 months, claims running at 5 and
# at 30 months -- the second past the rung the clock pools at -- and forces from
# 1e-5 to 5e-3 for the low-force product.
_IP_ROWS = (
    (1, 25, "F", "manual", 60, 500.0, 30.0, 50000.0, 0, 0.02, 0, 25),
    (3, 39, "F", "skilled", 180, 1500.0, 60.0, 150000.0, 3, 0.03, 5, 39),
    (16, 37, "M", "manual", 60, 4000.0, 75.0, 300000.0, 6, 0.025, 5, 37),
    (25, 38, "F", "manual", 300, 500.0, 30.0, 250000.0, 0, 0.035, 30, 36),
    (40, 50, "M", "manual", 300, 4000.0, 75.0, 500000.0, 6, 0.04, 0, 50),
)


def ip_policies() -> pl.DataFrame:
    """Return the income protection book; ``low_force`` spans three decades."""
    book = pl.DataFrame([dict(zip(_IP_COLUMNS, row, strict=True)) for row in _IP_ROWS])
    return book.with_columns(
        low_force=1e-5 * 500.0 ** ((pl.col("policy_id") - 1) / 39.0)
    )


def di_book(n: int = 12, seed: int = 11) -> pl.DataFrame:
    """Return active policies on the ``ip_basis`` product, cover to 65."""
    rng = random.Random(seed)  # noqa: S311 -- reproducible test data
    ages = [rng.randint(45, 62) for _ in range(n)]
    return pl.DataFrame(
        {
            "policy_id": list(range(1, n + 1)),
            "issue_age": ages,
            "term_months": [(65 - a) * 12 for a in ages],
            "monthly_benefit": [
                float(rng.choice([3000, 5000, 8000])) for _ in range(n)
            ],
        }
    )


def three_book(n: int = 12, seed: int = 5) -> pl.DataFrame:
    """Return policies on the three-state product, horizons from 7 to 60 months."""
    rng = random.Random(seed)  # noqa: S311 -- reproducible test data
    return pl.DataFrame(
        {
            "policy_id": list(range(1, n + 1)),
            "term_months": [
                rng.choice([12, 13, 24, 30, 36, 48, 60, 7]) for _ in range(n)
            ],
            "lam": [rng.uniform(0.01, 0.2) for _ in range(n)],
            "mu": [rng.uniform(0.01, 0.1) for _ in range(n)],
            "rho": [rng.uniform(0.1, 0.9) for _ in range(n)],
            "ben": [rng.uniform(100.0, 1000.0) for _ in range(n)],
            "prem": [rng.uniform(1.0, 50.0) for _ in range(n)],
            "sa": [rng.uniform(1000.0, 50000.0) for _ in range(n)],
            "rate": [rng.uniform(0.0, 0.08) for _ in range(n)],
        }
    )


def pooled_book(n: int = 12, seed: int = 3) -> pl.DataFrame:
    """Return policies on the pooled product; claims run from 0 to 30 months."""
    rng = random.Random(seed)  # noqa: S311 -- reproducible test data
    return pl.DataFrame(
        {
            "policy_id": list(range(1, n + 1)),
            "term_months": [rng.choice([24, 25, 36, 37, 48, 72]) for _ in range(n)],
            "inc": [rng.uniform(0.001, 0.02) for _ in range(n)],
            "dth": [rng.uniform(0.0005, 0.01) for _ in range(n)],
            "ben": [rng.uniform(100.0, 1000.0) for _ in range(n)],
            "wait": [rng.choice([0, 1, 3, 6]) for _ in range(n)],
            "mo": [rng.choice([0, 2, 5, 9, 30]) for _ in range(n)],
        }
    )


# --- products ------------------------------------------------------------------------


def _projected(mp: pl.DataFrame) -> ActuarialFrame:
    af = ActuarialFrame(mp)
    return af.projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )


def _ip_graph(af: ActuarialFrame, *, monthly: bool) -> StateGraph:
    """Declare income protection: annual forces pooled at 24, or monthly and full."""
    tables = ip_tables("grid_ipm" if monthly else "grid_ip")
    g = StateGraph("grid_income_protection", states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=None if monthly else IP_ULTIMATE_AFTER)
    on_claim = g.time_in("disabled")
    age_at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    mortality = tables["mortality"].lookup(age=af.attained_age, sex=af.sex)
    incidence = tables["incidence"].lookup(age=af.attained_age) * tables[
        "occupation"
    ].lookup(occ_class=af.occ_class)
    select = tables["recovery_select"].lookup(
        age_at_claim=age_at_claim, claim_month=on_claim.clip(0, 23)
    )
    ultimate = tables["recovery"].lookup(age=af.attained_age)
    if monthly:
        g.probability("active", "disabled", incidence / 12.0)
        g.probability("active", "dead", mortality / 12.0)
        g.probability(
            "disabled",
            "active",
            when(on_claim < 24).then(select / 12.0).otherwise(ultimate / 12.0),
        )
        g.probability("disabled", "dead", mortality * 3.4 / 12.0)
    else:
        g.intensity("active", "disabled", incidence)
        g.intensity("active", "dead", mortality)
        g.intensity(
            "disabled", "active", when(on_claim < 24).then(select).otherwise(ultimate)
        )
        g.intensity("disabled", "dead", mortality * 3.4)
    _ip_payments(g, af, on_claim)
    return g


def _ip_payments(g: StateGraph, af: ActuarialFrame, on_claim: object) -> None:
    g.pays(
        af.monthly_benefit,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
        pattern=when(on_claim < af.waiting_months).then(0.0).otherwise(1.0),
    )
    g.collects(
        af.monthly_premium,
        while_in="active",
        timing="beginning_of_period",
        name="premium",
    )
    g.pays(af.sum_assured, on=("*", "dead"), name="death_benefit")


def _ip_answers(af: ActuarialFrame, g: StateGraph) -> dict[str, Answer]:
    running: dict[str, Any] = {
        "time_in": af.months_on_claim,
        "entry": {"age_at_claim": af.age_at_claim},
    }
    af.lives_on_claim = g.occupancy(af, state="disabled")
    af.benefit_paid = g.cashflow(af, "benefit")
    af.premium_collected = g.cashflow(af, "premium")
    af.death_paid = g.cashflow(af, "death_benefit")
    af.active_reserve = g.held_reserve(af, state="active", discount=RISING)
    af.claim_reserve_of_new_claims = g.held_reserve(
        af, state="disabled", discount=RISING
    )
    af.value_at_start = g.reserve(af, given="active", discount=RISING)
    af.value_at_a_number = g.reserve(af, given="active", discount=0.04)
    af.lives_of_running_claims = g.occupancy(
        af, state="disabled", given="disabled", **running
    )
    af.benefit_of_running_claims = g.cashflow(
        af, "benefit", given="disabled", **running
    )
    af.running_claim_reserve = g.held_reserve(
        af, state="disabled", given="disabled", discount=RISING, **running
    )
    af.value_of_running_claims = g.reserve(
        af, given="disabled", discount=af.valuation_rate, **running
    )
    return {
        "lives_on_claim": Answer("occupancy", "disabled"),
        "benefit_paid": Answer("cashflow"),
        "premium_collected": Answer("cashflow"),
        "death_paid": Answer("cashflow"),
        "active_reserve": Answer("held", "active"),
        "claim_reserve_of_new_claims": Answer("held", "disabled"),
        "value_at_start": Answer("value0"),
        "value_at_a_number": Answer("value0"),
        "lives_of_running_claims": Answer("occupancy", "disabled", "disabled"),
        "benefit_of_running_claims": Answer("cashflow", given="disabled"),
        "running_claim_reserve": Answer("held", "disabled", "disabled"),
        "value_of_running_claims": Answer("value0", given="disabled"),
    }


def ip_reserve(mp: pl.DataFrame) -> Product:
    """Income protection on annual forces, the claim clock pooled at 24 months."""
    af = _projected(mp)
    af.attained_age = af.issue_age + af.month // 12
    g = _ip_graph(af, monthly=False)
    return af, g, _ip_answers(af, g)


def ip_reserve_full(mp: pl.DataFrame) -> Product:
    """Income protection on monthly probabilities, the claim clock never pooled."""
    af = _projected(mp)
    af.attained_age = af.issue_age + af.month // 12
    g = _ip_graph(af, monthly=True)
    return af, g, _ip_answers(af, g)


def ip_low_force(mp: pl.DataFrame) -> Product:
    """Income protection on forces whose every total is below 0.01 a year."""
    af = _projected(mp)
    af.force = af.low_force * (1.0 + af.month / 1200.0)
    g = StateGraph("grid_low_force", states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=IP_ULTIMATE_AFTER)
    on_claim = g.time_in("disabled")
    g.intensity("active", "disabled", af.force)
    g.intensity("active", "dead", af.force * 0.5)
    g.intensity("disabled", "active", af.force * 0.25)
    g.intensity("disabled", "dead", af.force * 0.25)
    _ip_payments(g, af, on_claim)
    running: dict[str, Any] = {"time_in": af.months_on_claim}
    af.lives_on_claim = g.occupancy(af, state="disabled")
    af.benefit_paid = g.cashflow(af, "benefit")
    af.premium_collected = g.cashflow(af, "premium")
    af.death_paid = g.cashflow(af, "death_benefit")
    af.active_reserve = g.held_reserve(af, state="active", discount=RISING)
    af.value_at_start = g.reserve(af, given="active", discount=0.04)
    af.lives_of_running_claims = g.occupancy(
        af, state="disabled", given="disabled", **running
    )
    af.running_claim_reserve = g.held_reserve(
        af, state="disabled", given="disabled", discount=RISING, **running
    )
    return (
        af,
        g,
        {
            "lives_on_claim": Answer("occupancy", "disabled"),
            "benefit_paid": Answer("cashflow"),
            "premium_collected": Answer("cashflow"),
            "death_paid": Answer("cashflow"),
            "active_reserve": Answer("held", "active"),
            "value_at_start": Answer("value0"),
            "lives_of_running_claims": Answer("occupancy", "disabled", "disabled"),
            "running_claim_reserve": Answer("held", "disabled", "disabled"),
        },
    )


def di(mp: pl.DataFrame) -> Product:
    """Run the ``ip_basis`` disability product: select termination on a full grid."""
    t = ip_book.ip_tables("grid_di")
    af = _projected(mp)
    af.attained_age = af.issue_age + af.month // 12
    g = StateGraph(
        "grid_di", states=["active", "disabled", "lapsed", "dead", "off_claim"]
    )
    g.clock("disabled", ultimate_after=None)
    oc = g.time_in("disabled")
    aac = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    g.probability("active", "disabled", t["ix"].lookup(age=af.attained_age))
    g.probability("active", "lapsed", t["wx"].lookup(age=af.attained_age))
    g.probability("active", "dead", t["qx"].lookup(age=af.attained_age))
    g.probability(
        "disabled",
        "off_claim",
        when(oc < 24)
        .then(t["select"].lookup(age_at_claim=aac, claim_month=oc.clip(0, 23)))
        .otherwise(t["ultimate"].lookup(age=af.attained_age)),
    )
    g.pays(
        af.monthly_benefit,
        while_in="disabled",
        timing="beginning_of_period",
        name="benefit",
    )
    af.occ = g.occupancy(af, state="disabled")
    af.cash = g.cashflow(af, "benefit")
    af.held_d = g.held_reserve(af, state="disabled", discount=0.04)
    af.held_a = g.held_reserve(af, state="active", discount=0.04)
    af.v0 = g.reserve(af, given="active", discount=0.04)
    return (
        af,
        g,
        {
            "occ": Answer("occupancy", "disabled"),
            "cash": Answer("cashflow"),
            "held_d": Answer("held", "disabled"),
            "held_a": Answer("held", "active"),
            "v0": Answer("value0"),
        },
    )


def three(mp: pl.DataFrame) -> Product:
    """Healthy, sick and dead on forces, no clock; sickness incidence rising."""
    af = _projected(mp)
    g = StateGraph("grid_three", states=["healthy", "sick", "dead"])
    g.intensity("healthy", "sick", af.lam * (1.0 + af.month / 240.0))
    g.intensity("healthy", "dead", af.mu)
    g.intensity("sick", "healthy", af.rho)
    g.intensity("sick", "dead", af.mu * 2.5)
    g.pays(af.ben, while_in="sick", timing="end_of_period", name="benefit")
    g.collects(
        af.prem, while_in="healthy", timing="beginning_of_period", name="premium"
    )
    g.pays(af.sa, on=("*", "dead"), name="death")
    af.occ_s = g.occupancy(af, state="sick")
    af.occ_h = g.occupancy(af, state="healthy")
    af.occ_d = g.occupancy(af, state="dead")
    af.cash_b = g.cashflow(af, "benefit")
    af.cash_p = g.cashflow(af, "premium")
    af.cash_d = g.cashflow(af, "death")
    af.held_h = g.held_reserve(af, state="healthy", discount=0.04)
    af.held_s = g.held_reserve(af, state="sick", discount=af.rate)
    af.v0 = g.reserve(af, given="healthy", discount=RISING)
    af.v0s = g.reserve(af, given="sick", discount=0.04)
    return (
        af,
        g,
        {
            "occ_s": Answer("occupancy", "sick", "healthy"),
            "occ_h": Answer("occupancy", "healthy", "healthy"),
            "occ_d": Answer("occupancy", "dead", "healthy"),
            "cash_b": Answer("cashflow", given="healthy"),
            "cash_p": Answer("cashflow", given="healthy"),
            "cash_d": Answer("cashflow", given="healthy"),
            "held_h": Answer("held", "healthy", "healthy"),
            "held_s": Answer("held", "sick", "healthy"),
            "v0": Answer("value0", given="healthy"),
            "v0s": Answer("value0", given="sick"),
        },
    )


def pooled_recovery(months_on_claim: int) -> float:
    """Return the pooled product's monthly recovery after ``months_on_claim``."""
    return 0.2 - 0.02 * months_on_claim if months_on_claim < 6 else 0.05


def pooled(mp: pl.DataFrame) -> Product:
    """Probabilities with a clock pooled at 12 months and a waiting period."""
    af = _projected(mp)
    g = StateGraph("grid_pooled", states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=POOLED_ULTIMATE_AFTER)
    oc = g.time_in("disabled")
    g.probability("active", "disabled", af.inc)
    g.probability("active", "dead", af.dth)
    g.probability(
        "disabled", "active", when(oc < 6).then(0.2 - 0.02 * oc).otherwise(0.05)
    )
    g.probability("disabled", "dead", af.dth * 2.0)
    g.pays(
        af.ben,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
        pattern=when(oc < af.wait).then(0.0).otherwise(1.0),
    )
    af.occ = g.occupancy(af, state="disabled")
    af.cash = g.cashflow(af, "benefit")
    af.held = g.held_reserve(af, state="disabled", discount=0.03)
    af.v0 = g.reserve(af, given="active", discount=0.03)
    running: dict[str, Any] = {"time_in": af.mo}
    af.occ_r = g.occupancy(af, state="disabled", given="disabled", **running)
    af.held_r = g.held_reserve(
        af, state="disabled", given="disabled", discount=0.03, **running
    )
    af.v0_r = g.reserve(af, given="disabled", discount=0.03, **running)
    return (
        af,
        g,
        {
            "occ": Answer("occupancy", "disabled"),
            "cash": Answer("cashflow"),
            "held": Answer("held", "disabled"),
            "v0": Answer("value0"),
            "occ_r": Answer("occupancy", "disabled", "disabled"),
            "held_r": Answer("held", "disabled", "disabled"),
            "v0_r": Answer("value0", given="disabled"),
        },
    )


PRODUCTS: dict[str, Callable[[pl.DataFrame], Product]] = {
    "ip_reserve": ip_reserve,
    "ip_reserve_full": ip_reserve_full,
    "ip_low_force": ip_low_force,
    "di": di,
    "three": three,
    "pooled": pooled,
}
BOOKS: dict[str, Callable[[], pl.DataFrame]] = {
    "ip_reserve": ip_policies,
    "ip_reserve_full": ip_policies,
    "ip_low_force": ip_policies,
    "di": di_book,
    "three": three_book,
    "pooled": pooled_book,
}
