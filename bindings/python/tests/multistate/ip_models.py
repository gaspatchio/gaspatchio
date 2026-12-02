# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Income protection on the synthetic basis, written as a referee model.

One active policy, a level monthly benefit paid at the start of each month on
claim, cover and benefit ending at the expiry age. The disabled state carries a
months-on-claim clock; claim termination is select (age at claim x months on
claim) for the first ``SELECT_MONTHS`` and ultimate (attained age) after.
"""

from __future__ import annotations

from tests.multistate import ip_basis
from tests.multistate.referee import BOP, Edge, RefModel, Sojourn

_ACTIVE_EXITS = (("active", "disabled"), ("active", "lapsed"), ("active", "dead"))


def ip_ref_model(
    issue_age: int,
    benefit: float,
    k: int | None,
    *,
    recovery_share: float | None = None,
) -> RefModel:
    """Build the referee model for one active policy.

    ``issue_age`` is the age at valuation, ``benefit`` the monthly benefit,
    ``k`` the disabled clock's ``ultimate_after`` (``None``: the full grid).

    With ``recovery_share=None`` claim termination is one combined exit,
    ``disabled -> off_claim``, as the basis publishes it. With
    ``recovery_share=s`` it splits: ``disabled -> active`` at ``s`` times the
    rate and ``disabled -> dead`` at ``1 - s`` times it. The split model has no
    ``off_claim`` state: nothing would reach it, and a state no life can enter
    would only be noise in every per-state output.

    A ``k`` below ``SELECT_MONTHS`` pools select durations whose rate depends on
    the claim start; the pooled rung has no claim start, so solving refuses.
    """
    if recovery_share is not None and not 0.0 <= recovery_share <= 1.0:
        msg = f"recovery_share={recovery_share} is not a share in [0, 1]"
        raise ValueError(msg)
    act = ip_basis.active_rates()
    active_rate = {
        "disabled": dict(zip(act["age"], act["ix_m"], strict=True)),
        "lapsed": dict(zip(act["age"], act["wx_m"], strict=True)),
        "dead": dict(zip(act["age"], act["qx_m"], strict=True)),
    }
    sel = {(a, d): r for a, d, r in ip_basis.ctr_select().iter_rows()}
    ult = dict(ip_basis.ctr_ultimate().iter_rows())
    sel_k = ip_basis.SELECT_MONTHS

    def termination(t: int, d: int | None, et: int | None) -> float:
        if d is None:
            msg = "claim termination needs the months-on-claim counter"
            raise ValueError(msg)
        if d >= sel_k:
            return ult[issue_age + t // 12]
        if et is None:
            msg = (
                f"select claim termination at months on claim {d} needs the "
                f"claim start, but the cell is pooled: ultimate_after={k} is "
                f"below the {sel_k}-month select period"
            )
            raise ValueError(msg)
        return sel[(issue_age + et // 12, d)]

    def prob(e: Edge, t: int, d: int | None, et: int | None) -> float:
        src, dst = e
        if src == "active":
            return active_rate[dst][issue_age + t // 12]
        rate = termination(t, d, et)
        if recovery_share is None:
            return rate
        return recovery_share * rate if dst == "active" else (1 - recovery_share) * rate

    if recovery_share is None:
        states: tuple[str, ...] = ("active", "disabled", "lapsed", "dead", "off_claim")
        claim_exits: tuple[Edge, ...] = (("disabled", "off_claim"),)
    else:
        states = ("active", "disabled", "lapsed", "dead")
        claim_exits = (("disabled", "active"), ("disabled", "dead"))

    return RefModel(
        states=states,
        clocks={"disabled": k},
        edges=(*_ACTIVE_EXITS, *claim_exits),
        prob=prob,
        horizon=(ip_basis.EXPIRY_AGE - issue_age) * 12,
        v=lambda _t: ip_basis.V_MONTHLY,
        sojourns=(Sojourn("benefit", "disabled", BOP, lambda _t, _d, _et: benefit),),
    )
