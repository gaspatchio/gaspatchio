# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

# The single-letter capitals are the claim-triangle notation: A active lives,
# D lives on claim by (t, d), V value by (t, d), R termination rate, T horizon.
# ruff: noqa: N806

"""A hand-written NumPy baseline for the disabled life reserve.

The way a disabled life reserve is often written by hand: a Python loop over
model points and over months, vectorised with NumPy over the months on claim.
Each model point carries its own claim triangle, every (t, d) cell tracked on
its own, select termination by age at claim and months on claim for the first
24 months and ultimate termination by attained age after. Returns the same
four outputs per policy as ``tests.multistate.dlr_reference.run``: lives
active, lives on claim, benefit outgo and the DLR, one value per month.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from tests.multistate.ip_basis import (
    AGES,
    MIN_AGE,
    V_MONTHLY,
    active_rates,
    ctr_select,
    ctr_ultimate,
)
from tests.multistate.ip_basis import (
    SELECT_MONTHS as K,
)

if TYPE_CHECKING:
    import polars as pl


def run(mp: pl.DataFrame) -> dict[int, dict[str, np.ndarray]]:
    """Project every model point through its own claim triangle."""
    act = active_rates()
    q, w, inc = (act[c].to_numpy() for c in ("qx_m", "wx_m", "ix_m"))
    sel = (
        ctr_select()
        .sort("age_at_claim", "claim_month")["ctr"]
        .to_numpy()
        .reshape(len(AGES), K)
    )
    ult = ctr_ultimate()["ctr"].to_numpy()
    out = {}
    for pid, x0, benefit, T in mp.select(
        "policy_id", "issue_age", "monthly_benefit", "term_months"
    ).iter_rows():
        ai = x0 - MIN_AGE + np.arange(T + 1) // 12  # attained-age index per month
        # termination rate grid R[t, d]: select by (age at claim start, d), then
        # ultimate
        t_idx, d_idx = np.meshgrid(np.arange(T + 1), np.arange(T + 1), indexing="ij")
        start = np.clip(t_idx - d_idx, 0, None)
        R = np.where(
            d_idx < K, sel[ai[start], np.minimum(d_idx, K - 1)], ult[ai[t_idx]]
        )
        surv = 1 - R
        pay = (np.arange(T + 1) < T) * benefit
        A = np.empty(T + 1)
        A[0] = 1.0
        D = np.zeros((T + 1, T + 1))
        for t in range(T):
            A[t + 1] = A[t] * (1 - q[ai[t]] - w[ai[t]] - inc[ai[t]])
            D[t + 1, 0] = A[t] * inc[ai[t]]
            D[t + 1, 1 : t + 2] = D[t, : t + 1] * surv[t, : t + 1]
        V = np.zeros((T + 2, T + 2))
        for t in range(T, -1, -1):
            V[t, : T + 1] = pay[t] + V_MONTHLY * surv[t] * V[t + 1, 1 : T + 2]
        on_claim = D.sum(axis=1)
        out[pid] = {
            "active": A,
            "on_claim": on_claim,
            "benefit_outgo": pay * on_claim,
            "dlr": (D * V[: T + 1, : T + 1]).sum(axis=1),
        }
    return out
