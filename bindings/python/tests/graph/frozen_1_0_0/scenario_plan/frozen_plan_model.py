# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0
# ruff: noqa: INP001

"""Expected claims from a mortality file, the model a scenario plan runs."""

from pathlib import Path

from gaspatchio import ActuarialFrame
from gaspatchio.assumptions import Table

HERE = Path(__file__).resolve().parent

MORTALITY = Table(
    name="frozen_plan_mortality",
    source=HERE / "assumptions" / "frozen_plan_mortality.parquet",
    dimensions={"age": "age"},
    value="qx",
)


def main(af: ActuarialFrame) -> ActuarialFrame:
    """Price each policy's expected claims for the year."""
    af.qx = MORTALITY.lookup(age=af.age)
    af.claims = af.sum_assured * af.qx
    return af
