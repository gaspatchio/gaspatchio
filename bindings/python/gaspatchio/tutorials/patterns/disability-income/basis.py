# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The basis as lookup tables, and the projection every step runs on.

``assumptions.py`` holds the numbers as plain Polars, so the numpy reference
can read them too; this file turns them into tables and lays the monthly
projection, so the six steps share one of each.
"""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING

from assumptions import active_rates, termination_select, termination_ultimate

from gaspatchio.assumptions import Table

if TYPE_CHECKING:
    from gaspatchio import ActuarialFrame


def tables() -> dict[str, Table]:
    """Return the five tables of the basis, each a monthly probability."""
    rates, by_age = active_rates(), {"age": "age"}
    return {
        name: Table(name=name, source=rates, dimensions=by_age, value=name)
        for name in ("mortality", "lapse", "incidence")
    } | {
        "termination_select": Table(
            name="termination_select",
            source=termination_select(),
            dimensions={
                "age_at_claim": "age_at_claim",
                "months_on_claim": "months_on_claim",
            },
            value="termination",
        ),
        "termination_ultimate": Table(
            name="termination_ultimate",
            source=termination_ultimate(),
            dimensions=by_age,
            value="termination",
        ),
    }


def project(af: ActuarialFrame) -> ActuarialFrame:
    """Lay each policy's months of cover, and its attained age in each month.

    Boundary ``t`` is the start of month ``t``; boundary ``term_months`` is the
    end of cover. Attained age is in whole years, ``age + t // 12``.
    """
    af = af.projection.set(
        valuation_date=datetime.date(2025, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    af.attained_age = af.age + af.month // 12
    return af
