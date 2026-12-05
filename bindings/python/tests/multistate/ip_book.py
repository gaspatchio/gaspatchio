# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The synthetic income protection basis as tables, and a book projected on it.

Shared by the fold's tests: active decrements by attained age, claim
termination select by age at claim and months on claim for 24 months, then
ultimate by attained age (``ip_basis``), and the projection the prototype's
gates used -- monthly to age 65, attained age by month.
"""

from __future__ import annotations

import datetime
from functools import cache
from typing import TYPE_CHECKING

import polars as pl

from gaspatchio import ActuarialFrame
from gaspatchio.assumptions import Table
from tests.multistate import ip_basis

if TYPE_CHECKING:
    from collections.abc import Sequence

VALUATION = datetime.date(2026, 1, 1)


@cache
def ip_tables(prefix: str) -> dict[str, Table]:
    """Register the basis as tables named ``<prefix>_<rate>``."""
    act = ip_basis.active_rates()

    def by_age(name: str, value: str) -> Table:
        return Table(
            name=f"{prefix}_{name}", source=act, dimensions={"age": "age"}, value=value
        )

    return {
        "ix": by_age("ix", "ix_m"),
        "wx": by_age("wx", "wx_m"),
        "qx": by_age("qx", "qx_m"),
        "select": Table(
            name=f"{prefix}_ctr_select",
            source=ip_basis.ctr_select(),
            dimensions={"age_at_claim": "age_at_claim", "claim_month": "claim_month"},
            value="ctr",
        ),
        "ultimate": Table(
            name=f"{prefix}_ctr_ultimate",
            source=ip_basis.ctr_ultimate(),
            dimensions={"age": "age"},
            value="ctr",
        ),
    }


def policies(issue_ages: Sequence[int], **columns: Sequence[object]) -> pl.DataFrame:
    """Return one policy per issue age, a unit benefit to 65, and ``columns``."""
    return pl.DataFrame(
        {
            "policy_id": list(range(1, len(issue_ages) + 1)),
            "issue_age": list(issue_ages),
            "term_months": [(ip_basis.EXPIRY_AGE - age) * 12 for age in issue_ages],
            "monthly_benefit": [1.0] * len(issue_ages),
            **{name: list(values) for name, values in columns.items()},
        }
    )


def projected(book: pl.DataFrame, *, frequency: str = "monthly") -> ActuarialFrame:
    """Project ``book`` to age 65 at ``frequency``, with attained age by period."""
    af = ActuarialFrame(book)
    af = af.projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency=frequency,
    )
    af.attained_age = af.issue_age + af.month // 12
    return af
