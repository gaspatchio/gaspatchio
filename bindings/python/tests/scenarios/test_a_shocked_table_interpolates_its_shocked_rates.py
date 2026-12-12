# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""An interpolated read under a scenario shock reads the shocked rates (11.1.44).

A +10% shock on the incidence table moves every pivot's rate by 10%, so the
line between two shocked pivots is 1.1 times the line between the base ones:
the read lowers against the table shocked for each scenario, as an exact
read does.
"""

from __future__ import annotations

import polars as pl
import pytest

from gaspatchio.assumptions import Table
from gaspatchio.frame import ActuarialFrame
from gaspatchio.scenarios import ScenarioRun, Sum
from gaspatchio.scenarios.shocks import MultiplicativeShock


@pytest.mark.parametrize("batch_size", [1, 2])
def test_a_shocked_table_interpolates_its_shocked_rates(batch_size: int) -> None:
    table = Table(
        name="interp_shocked_inc",
        source=pl.DataFrame({"age": [30, 35, 40], "rate": [0.010, 0.015, 0.025]}),
        dimensions={"age": "age"},
        value="rate",
    )

    def model_fn(af):  # noqa: ANN202
        af.rate = table.lookup(age=af.age, interpolate="age")
        return af

    plan = ScenarioRun(
        shocks={
            "BASE": [],
            "UP": [MultiplicativeShock(factor=1.1, table="interp_shocked_inc")],
        },
        base_tables={"interp_shocked_inc": table},
        aggregations=(Sum("rate").alias("total").over("scenario_id"),),
    )
    result = plan.run(
        ActuarialFrame({"policy_id": [1, 2], "age": [32.5, 37.0]}),
        model_fn,
        batch_size=batch_size,
    )
    totals = dict(result.aggregations["total"].iter_rows())

    def line(rates: list[float]) -> float:
        # 11.1.44 in its own order, at 32.5 (30 to 35) and 37.0 (35 to 40).
        return (rates[0] + 0.5 * (rates[1] - rates[0])) + (
            rates[1] + 0.4 * (rates[2] - rates[1])
        )

    assert totals["BASE"] == line([0.010, 0.015, 0.025])
    assert totals["UP"] == line([0.010 * 1.1, 0.015 * 1.1, 0.025 * 1.1])
