# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0
# ruff: noqa: INP001

"""The scenario plan: the base mortality, and mortality shocked up by a fifth."""

import frozen_plan_model

from gaspatchio.scenarios import MultiplicativeShock, ScenarioRun, Sum

SCENARIO_RUN = ScenarioRun(
    shocks={
        "BASE": [],
        "MORT_UP": [MultiplicativeShock(factor=1.2, table="frozen_plan_mortality")],
    },
    aggregations=(Sum("claims").alias("claims").over("scenario_id"),),
)
MODEL_FN = frozen_plan_model.main
