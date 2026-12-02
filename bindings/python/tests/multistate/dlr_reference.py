# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Independent reference: the per-model-point claim triangle, cell by cell.

D[t, d] = expected lives on claim at the start of month t with claim duration d.
Every (t, d) cell is tracked individually -- there is no select/ultimate bucket
collapse -- so agreement with any other implementation is a real check.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from tests.multistate.ip_basis import (
    SELECT_MONTHS,
    V_MONTHLY,
    active_rates,
    ctr_select,
    ctr_ultimate,
)

if TYPE_CHECKING:
    import polars as pl


def run(mp: pl.DataFrame, *, v: float = V_MONTHLY) -> dict[int, dict[str, np.ndarray]]:
    """Project every model point through its own claim triangle.

    Each month on claim is discounted back one month by ``v``: the basis'
    ``V_MONTHLY`` unless given, 1.0 for the reserve undiscounted.
    """
    act = active_rates()
    q = dict(zip(act["age"], act["qx_m"], strict=True))
    w = dict(zip(act["age"], act["wx_m"], strict=True))
    inc = dict(zip(act["age"], act["ix_m"], strict=True))
    sel = {(a, d): r for a, d, r in ctr_select().iter_rows()}
    ult = dict(ctr_ultimate().iter_rows())

    out = {}
    for pid, x0, benefit, big_t in mp.select(
        "policy_id", "issue_age", "monthly_benefit", "term_months"
    ).iter_rows():
        age = np.array([x0 + t // 12 for t in range(big_t + 1)])
        pay = (np.arange(big_t + 1) < big_t).astype(float)

        def rate(t: int, d: int, x0: int = x0, age: np.ndarray = age) -> float:
            if d < SELECT_MONTHS:
                return sel[(x0 + (t - d) // 12, d)]
            return ult[age[t]]

        active = np.zeros(big_t + 1)
        active[0] = 1.0
        lives = np.zeros((big_t + 1, big_t + 1))
        for t in range(big_t):
            a = age[t]
            active[t + 1] = active[t] * (1 - q[a] - w[a] - inc[a])
            lives[t + 1, 0] = active[t] * inc[a]
            for d in range(t + 1):
                lives[t + 1, d + 1] = lives[t, d] * (1 - rate(t, d))

        value = np.zeros((big_t + 2, big_t + 2))
        for t in range(big_t, -1, -1):
            for d in range(t + 1):
                value[t, d] = (
                    benefit * pay[t] + v * (1 - rate(t, d)) * value[t + 1, d + 1]
                )

        out[pid] = {
            "active": active,
            "on_claim": lives.sum(axis=1),
            "benefit_outgo": benefit * pay * lives.sum(axis=1),
            "dlr": (lives * value[: big_t + 1, : big_t + 1]).sum(axis=1),
        }
    return out
