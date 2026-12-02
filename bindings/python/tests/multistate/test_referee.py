# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The referee against numbers worked by hand and an independent reference."""

from __future__ import annotations

import math

import pytest

from tests.multistate import dlr_reference, ip_basis
from tests.multistate.ip_models import ip_ref_model
from tests.multistate.referee import (
    BOP,
    EOP,
    RefModel,
    RefResult,
    Sojourn,
    Transition,
    solve,
)

P = {
    ("active", "disabled"): 0.08,
    ("active", "dead"): 0.02,
    ("disabled", "active"): 0.20,
    ("disabled", "dead"): 0.05,
}


def _three_state() -> RefModel:
    return RefModel(
        states=("active", "disabled", "dead"),
        clocks={},
        edges=tuple(P),
        prob=lambda e, _t, _d, _et: P[e],
        horizon=3,
        v=lambda _t: 1 / 1.04,
        sojourns=(
            Sojourn("premium", "active", EOP, lambda _t, _d, _et: -1200.0),
            Sojourn("annuity", "disabled", EOP, lambda _t, _d, _et: 12000.0),
        ),
        transitions=(
            Transition("death_a", ("active", "dead"), lambda _t: 100000.0),
            Transition("death_d", ("disabled", "dead"), lambda _t: 100000.0),
        ),
    )


def _conserved(r: RefResult, horizon: int) -> None:
    for t in range(horizon + 1):
        total = sum(r.occupancy[s][t] for s in r.occupancy)
        assert math.isclose(total, 1.0, abs_tol=1e-12), (t, total)


def test_three_state_worked_example() -> None:
    """Three periods, every payment at the end of the period, v = 1/1.04.

    Active pays a premium of 1,200 and dies (0.02) for 100,000 or disables
    (0.08); disabled is paid 12,000 and dies (0.05) for 100,000 or recovers
    (0.20). V(3) = 0 in both states, and

    V_A(t) = v * (-1200 + 0.02*100000 + 0.08*V_D(t+1) + 0.90*V_A(t+1))
    V_D(t) = v * (12000 + 0.05*100000 + 0.20*V_A(t+1) + 0.75*V_D(t+1))

    V_A(2) = 800 / 1.04                                     =    769.2308
    V_D(2) = 17000 / 1.04                                   = 16,346.1538
    V_A(1) = (800 + 1307.6923 + 692.3077) / 1.04            =  2,692.3077
    V_D(1) = (17000 + 153.8462 + 12259.6154) / 1.04         = 28,282.1746
    V_A(0) = (800 + 2262.5740 + 2423.0769) / 1.04           =  5,274.6643
    V_D(0) = (17000 + 538.4615 + 21211.6309) / 1.04         = 37,259.7043
    """
    a = solve(_three_state(), "active")
    d = solve(_three_state(), "disabled")
    assert math.isclose(sum(a.value0.values()), 5274.66, abs_tol=0.01)
    assert math.isclose(sum(d.value0.values()), 37259.70, abs_tol=0.01)


def test_occupancy_is_conserved() -> None:
    r = solve(_three_state(), "active")
    _conserved(r, 3)


def test_values_equal_discounted_cashflows() -> None:
    """Forward and backward agree: held reserves are the PV of later cashflows.

    Every stream in the worked example is paid at the end of the period, so a
    period-u payment is discounted u - t + 1 periods back to the start of t.
    """
    r = solve(_three_state(), "active")
    v = 1 / 1.04
    for name, cash in r.cashflow.items():
        for t in range(4):
            held = sum(r.held[(s, name)][t] for s in ("active", "disabled", "dead"))
            pv = sum(v ** (u - t + 1) * cash[u] for u in range(t, 3))
            assert math.isclose(held, pv, rel_tol=1e-12, abs_tol=1e-9), (name, t)
        pv0 = sum(v ** (u + 1) * cash[u] for u in range(3))
        assert math.isclose(r.value0[name], pv0, rel_tol=1e-12, abs_tol=1e-9)


@pytest.mark.parametrize("k", [None, 24])
def test_dlr_matches_the_claim_triangle_reference(k: int | None) -> None:
    mp = ip_basis.model_points(3, seed=11)
    ref = dlr_reference.run(mp)
    for pid, age, benefit in mp.select(
        "policy_id", "issue_age", "monthly_benefit"
    ).iter_rows():
        r = solve(ip_ref_model(age, benefit, k), "active")
        expected = ref[pid]
        assert len(r.occupancy["disabled"]) == len(expected["dlr"])
        for t, x in enumerate(r.held[("disabled", "benefit")]):
            assert math.isclose(x, expected["dlr"][t], rel_tol=1e-10, abs_tol=1e-9)
        for t, x in enumerate(r.occupancy["disabled"]):
            assert math.isclose(
                x, expected["on_claim"][t], rel_tol=1e-10, abs_tol=1e-12
            )
        for t, x in enumerate(r.occupancy["active"]):
            assert math.isclose(x, expected["active"][t], rel_tol=1e-10, abs_tol=1e-12)
        for t, x in enumerate(r.cashflow["benefit"]):
            assert math.isclose(
                x, expected["benefit_outgo"][t], rel_tol=1e-10, abs_tol=1e-9
            )


def test_ip_values_equal_discounted_cashflows() -> None:
    """The benefit is paid at the start of the month: no extra period of discount."""
    r = solve(ip_ref_model(60, 8000.0, None), "active")
    v = ip_basis.V_MONTHLY
    cash = r.cashflow["benefit"]
    big_t = len(cash) - 1
    for t in range(big_t + 1):
        held = sum(r.held[(s, "benefit")][t] for s in r.occupancy)
        pv = sum(v ** (u - t) * cash[u] for u in range(t, big_t))
        assert math.isclose(held, pv, rel_tol=1e-12, abs_tol=1e-9), t
    assert math.isclose(r.value0["benefit"], r.held[("active", "benefit")][0])


def test_a_pooled_rung_that_reads_the_claim_start_fails_loudly() -> None:
    """ultimate_after=12 pools select durations 12..23, whose rates need entry_t."""
    with pytest.raises(ValueError, match="pooled"):
        solve(ip_ref_model(60, 8000.0, 12), "active")


def test_recovery_variant_conserves_lives() -> None:
    model = ip_ref_model(54, 8000.0, None, recovery_share=0.6)
    assert "off_claim" not in model.states
    r = solve(model, "active")
    _conserved(r, model.horizon)
    # Recovered lives come back: more actives than with no recovery, from the
    # first period a claim can end (claims open at t=1, recover by t=2).
    whole = solve(ip_ref_model(54, 8000.0, None), "active")
    assert r.occupancy["active"][1] == whole.occupancy["active"][1]
    for t in range(2, model.horizon + 1):
        assert r.occupancy["active"][t] > whole.occupancy["active"][t], t


def test_recovery_share_zero_is_the_combined_termination_model() -> None:
    """All termination to death relabels the off-claim exit; nothing else moves."""
    split = solve(ip_ref_model(54, 8000.0, 24, recovery_share=0.0), "active")
    whole = solve(ip_ref_model(54, 8000.0, 24), "active")
    for t, x in enumerate(whole.held[("disabled", "benefit")]):
        assert math.isclose(split.held[("disabled", "benefit")][t], x, rel_tol=1e-14)
    for state in ("active", "disabled", "lapsed"):
        for t, x in enumerate(whole.occupancy[state]):
            assert math.isclose(split.occupancy[state][t], x, rel_tol=1e-14)


def _recovery_toy(recovery_d0: float, recovery_later: float) -> RefModel:
    rates = {
        ("active", "disabled"): 0.5,
        ("active", "dead"): 0.1,
        ("disabled", "dead"): 0.1,
    }

    def prob(e: tuple[str, str], _t: int, d: int | None, _et: int | None) -> float:
        if e == ("disabled", "active"):
            return recovery_d0 if d == 0 else recovery_later
        return rates[e]

    return RefModel(
        states=("active", "disabled", "dead"),
        clocks={"disabled": None},
        edges=(*rates, ("disabled", "active")),
        prob=prob,
        horizon=3,
        v=lambda _t: 1.0,
    )


def test_recovered_lives_reclaim_at_months_in_state_zero() -> None:
    """A recovered life that claims again starts its clock at 0.

    Rates: active->disabled 0.5, active->dead 0.1, disabled->dead 0.1,
    disabled->active 0.4 at months-in-state 0 and 0.1 after.

    t=1: active 0.4; (disabled, 0) 0.5; dead 0.1
    t=2: active 0.4*0.4 + 0.5*0.4 = 0.36   (0.20 of it recovered in period 1)
         (disabled, 0) 0.4*0.5 = 0.20; (disabled, 1) 0.5*0.5 = 0.25
         dead 0.1 + 0.04 + 0.05 = 0.19
    t=3: (disabled, 0) 0.36*0.5 = 0.18 -- 0.20*0.5 = 0.10 of it re-claims
         (disabled, 1) 0.20*0.5 = 0.10; (disabled, 2) 0.25*0.8 = 0.20
         active 0.36*0.4 + 0.20*0.4 + 0.25*0.1 = 0.249
         dead 0.19 + 0.036 + 0.02 + 0.025 = 0.271
    Without recovery, (disabled, 0) at t=3 is 0.16*0.5 = 0.08: the 0.10
    difference is the recovered lives, landing at months-in-state 0.
    """
    with_recovery = solve(_recovery_toy(0.4, 0.1), "active")
    assert with_recovery.occ_cells[3] == pytest.approx(
        {
            ("active", None, False): 0.249,
            ("disabled", 0, False): 0.18,
            ("disabled", 1, False): 0.10,
            ("disabled", 2, False): 0.20,
            ("dead", None, False): 0.271,
        },
        abs=1e-15,
    )
    without = solve(_recovery_toy(0.0, 0.0), "active")
    reclaimed = (
        with_recovery.occ_cells[3][("disabled", 0, False)]
        - without.occ_cells[3][("disabled", 0, False)]
    )
    assert math.isclose(reclaimed, 0.10, abs_tol=1e-15)
    _conserved(with_recovery, 3)


def test_seeded_lane_keeps_its_own_clock_and_pools_at_k() -> None:
    """A claim open at valuation runs on its own lane; entry_t is before t=0."""
    seen: set[tuple[int, int | None, int | None]] = set()

    def prob(e: tuple[str, str], t: int, d: int | None, et: int | None) -> float:
        if e[0] == "disabled":
            seen.add((t, d, et))
        return 0.1

    model = RefModel(
        states=("active", "disabled", "dead"),
        clocks={"disabled": 2},
        edges=(
            ("active", "disabled"),
            ("disabled", "active"),
            ("disabled", "dead"),
        ),
        prob=prob,
        horizon=3,
        v=lambda _t: 1.0,
        sojourns=(Sojourn("benefit", "disabled", BOP, lambda _t, _d, _et: 1.0),),
    )
    r = solve(model, "disabled", seed_d=1)
    # seed lane: (t=0, d=1, entry -1), then pooled at d=2 with no entry period;
    # the life that recovers in period 0 and re-claims in period 1 is at (2, 0).
    assert seen == {(0, 1, -1), (1, 2, None), (2, 2, None), (2, 0, 2)}
    assert ("disabled", 2, True) in r.occ_cells[2]
    assert ("disabled", 0, False) in r.occ_cells[2]
    # BoP benefit, v = 1: value at the seed is the expected months on claim.
    assert math.isclose(r.value0["benefit"], sum(r.occupancy["disabled"][:3]))


def test_solve_refuses_seeds_it_cannot_place() -> None:
    with pytest.raises(ValueError, match="no clock"):
        solve(_three_state(), "disabled", seed_d=2)
    with pytest.raises(ValueError, match="unknown"):
        solve(_three_state(), "retired")
    with pytest.raises(ValueError, match="negative"):
        solve(_recovery_toy(0.4, 0.1), "disabled", seed_d=-1)
