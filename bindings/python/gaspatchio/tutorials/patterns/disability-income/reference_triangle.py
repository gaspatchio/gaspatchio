# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""An independent reference for the disability income product, in plain numpy.

Written from the product statement in ``README.md`` and the tables in
``assumptions.py`` alone, without reading or importing the modelling framework,
so that its numbers can be compared with the framework's cell by cell. It uses
plain loops over policies, months and months on claim, in float64: clarity over
speed.

Readings I chose
----------------
1. "Reached" cells are structural, as the README lists them (active at
   valuation: ``1 <= t <= T``, ``0 <= d <= t - 1``; on claim at valuation:
   ``d = m + t``). ``V`` is filled in every reached cell (0 in row ``T``) and
   ``rate`` in every reached cell of rows ``0 .. T - 1``; every other cell of
   ``V`` and ``rate`` is NaN and of ``D`` is 0.
2. For a life active at valuation, ``m`` is taken as 0 whatever the
   ``months_on_claim`` column holds; ``age_at_claim`` is ignored for it and
   derived per cell as ``age + floor((t - d) / 12)``.
3. For a life on claim at valuation, ``A``, ``premium_income`` and ``alr`` are
   0 throughout (``VA`` is never needed).
4. Tables are read by exact age; an attained age or age at claim outside the
   tables raises ``ValueError`` rather than being clamped or extrapolated.
5. A ``status`` other than ``"active"`` or ``"disabled"`` raises ``ValueError``.
6. The ultimate rate for cell ``(t, d)`` reads the attained age of month ``t``
   (``x_t``), for a claim begun before or after valuation alike.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    import polars as pl

try:
    from . import assumptions
except ImportError:
    import assumptions  # type: ignore[no-redef]

K: int = assumptions.SELECT_MONTHS
W: int = assumptions.WAITING_MONTHS
V_MONTH: float = (1.0 + assumptions.ANNUAL_DISCOUNT) ** (-1.0 / 12.0)


def _active_table() -> dict[int, tuple[float, float, float]]:
    """Return ``age -> (mortality, lapse, incidence)`` monthly probabilities."""
    df = assumptions.active_rates()
    return {
        int(a): (float(q), float(w), float(i))
        for a, q, w, i in zip(
            df["age"], df["mortality"], df["lapse"], df["incidence"], strict=True
        )
    }


def _select_table() -> dict[tuple[int, int], float]:
    """Return ``(age_at_claim, months_on_claim) -> termination``."""
    df = assumptions.termination_select()
    return {
        (int(a), int(d)): float(r)
        for a, d, r in zip(
            df["age_at_claim"], df["months_on_claim"], df["termination"], strict=True
        )
    }


def _ultimate_table() -> dict[int, float]:
    """Return ``attained age -> termination``."""
    df = assumptions.termination_ultimate()
    return {int(a): float(r) for a, r in zip(df["age"], df["termination"], strict=True)}


def _lookup[KeyT, ValT](table: dict[KeyT, ValT], key: KeyT, what: str) -> ValT:
    """Read ``key`` from ``table`` exactly, raising a clear error on a miss."""
    if key not in table:
        msg = f"{what}: no table entry for {key!r}"
        raise ValueError(msg)
    return table[key]


def _termination(
    d: int,
    age_at_claim: int,
    attained: int,
    select: dict[tuple[int, int], float],
    ultimate: dict[int, float],
) -> float:
    """Return ``r(t, d)``: select on (age at claim, d) below K, else ultimate on x_t."""
    if d < K:
        return _lookup(select, (age_at_claim, d), "termination_select")
    return _lookup(ultimate, attained, "termination_ultimate")


def _run_one(
    row: dict[str, object],
    active: dict[int, tuple[float, float, float]],
    select: dict[tuple[int, int], float],
    ultimate: dict[int, float],
) -> dict[str, np.ndarray]:
    """Project one policy as the README states it."""
    status = str(row["status"])
    if status not in ("active", "disabled"):
        msg = f"policy {row['policy_id']}: unknown status {status!r}"
        raise ValueError(msg)
    is_active = status == "active"
    age = int(row["age"])  # type: ignore[call-overload]
    term = int(row["term_months"])  # type: ignore[call-overload]
    benefit = float(row["monthly_benefit"])  # type: ignore[arg-type]
    premium = float(row["monthly_premium"])  # type: ignore[arg-type]
    m = 0 if is_active else int(row["months_on_claim"])  # type: ignore[call-overload]
    age_at_claim_mp = int(row["age_at_claim"])  # type: ignore[call-overload]

    n_d = m + term + 1
    lives_a = np.zeros(term + 1)
    lives_d = np.zeros((term + 1, n_d))
    value_d = np.full((term + 1, n_d), np.nan)
    rate = np.full((term + 1, n_d), np.nan)
    reached = np.zeros((term + 1, n_d), dtype=bool)

    def x(t: int) -> int:
        return age + math.floor(t / 12)

    # Reached cells and their termination rates.
    for t in range(term + 1):
        cells = range(t) if is_active else (m + t,)
        for d in cells:
            reached[t, d] = True
            if t == term:
                continue
            a_claim = x(t - d) if is_active else age_at_claim_mp
            rate[t, d] = _termination(d, a_claim, x(t), select, ultimate)

    # Forward: lives.
    if is_active:
        lives_a[0] = 1.0
    else:
        lives_d[0, m] = 1.0
    for t in range(term):
        if is_active:
            q, w, i = _lookup(active, x(t), "active_rates")
            lives_a[t + 1] = lives_a[t] * (1.0 - q - w - i)
            lives_d[t + 1, 0] = lives_a[t] * i
        for d in range(n_d - 1):
            if not reached[t, d]:
                continue
            lives_d[t + 1, d + 1] = lives_d[t, d] * (1.0 - rate[t, d])

    # Backward: value per life on claim.
    for d in range(n_d):
        if reached[term, d]:
            value_d[term, d] = 0.0
    for t in range(term - 1, -1, -1):
        for d in range(n_d - 1):
            if not reached[t, d]:
                continue
            pays = benefit if d >= W else 0.0
            value_d[t, d] = pays + V_MONTH * (1.0 - rate[t, d]) * value_d[t + 1, d + 1]

    # Backward: value per active life.
    value_a = np.zeros(term + 1)
    if is_active:
        for t in range(term - 1, -1, -1):
            q, w, i = _lookup(active, x(t), "active_rates")
            value_a[t] = -premium + V_MONTH * (
                (1.0 - q - w - i) * value_a[t + 1] + i * value_d[t + 1, 0]
            )

    premium_income = np.zeros(term + 1)
    benefit_outgo = np.zeros(term + 1)
    dlr = np.zeros(term + 1)
    for t in range(term + 1):
        if t < term:
            premium_income[t] = premium * lives_a[t] if is_active else 0.0
            benefit_outgo[t] = benefit * float(lives_d[t, W:].sum())
        dlr[t] = sum(lives_d[t, d] * value_d[t, d] for d in range(n_d) if reached[t, d])
    alr = lives_a * value_a

    return {
        "active": lives_a,
        "on_claim": lives_d.sum(axis=1),
        "premium_income": premium_income,
        "benefit_outgo": benefit_outgo,
        "dlr": dlr,
        "alr": alr,
        "D": lives_d,
        "V": value_d,
        "rate": rate,
    }


def run(mp: pl.DataFrame) -> dict[int, dict[str, np.ndarray]]:
    """Project every policy in ``mp``, keyed by ``policy_id``."""
    active = _active_table()
    select = _select_table()
    ultimate = _ultimate_table()
    return {
        int(row["policy_id"]): _run_one(row, active, select, ultimate)
        for row in mp.iter_rows(named=True)
    }
