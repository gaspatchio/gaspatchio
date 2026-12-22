# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The level 1 and 2 tutorials answer what a plain month-by-month loop answers.

A projection of n months has n + 1 boundaries. A model that puts a cashflow on
every boundary adds up one month too many and still looks right, so each model
is held to a loop that steps through its months one at a time.
"""

import runpy
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.tutorial_cli import get_tutorials_dir

if TYPE_CHECKING:
    from pathlib import Path

LEVEL_1 = "level-1-hello-world"
LEVEL_2 = "level-2-assumptions"
STEP_03 = f"{LEVEL_1}/steps/03-time-shifting"
STEP_04 = f"{LEVEL_2}/steps/04-conditionals"
COMMISSION_MONTHS = 12
COMMISSION_RATE = 0.5


@dataclass(slots=True)
class Totals:
    """What one policy adds up to over the projection."""

    premiums: float = 0.0
    claims: float = 0.0
    expenses: float = 0.0
    commissions: float = 0.0
    deaths: float = 0.0
    lapses: float = 0.0
    in_force: float = 1.0

    @property
    def net(self) -> float:
        """Premiums less everything paid out."""
        return self.premiums - self.claims - self.expenses - self.commissions


def _run(model: str) -> tuple[list[dict[str, Any]], int]:
    """Run a tutorial model; return its policies as rows and its months."""
    folder: Path = get_tutorials_dir() / model
    module = runpy.run_path(str(folder / "model.py"))
    points = module.get("MODEL_POINTS")
    if points is None:
        points = pl.read_parquet(folder / "data" / "model_points.parquet")
    result = module["main"](ActuarialFrame(points)).collect()
    return result.to_dicts(), module["PROJECTION_MONTHS"]


def _at(rate: float | list[float], month: int) -> float:
    """Return the rate of a month, from one rate or a rate for each boundary."""
    return rate[month] if isinstance(rate, list) else rate


def _loop(row: dict[str, Any], months: int) -> Totals:
    """Step one policy through its months: premium, then deaths, then lapses."""
    mortality = row.get("qx_monthly", row.get("mort_rate_mth"))
    lapse = row.get("lapse_rate_monthly", row.get("lapse_rate_mth"))
    if "policy_term" in row:
        months = min(months, row["policy_term"] * 12 - row["duration_mth_init"])
    total = Totals()
    for month in range(months):
        premium = row["annual_premium"] / 12 * total.in_force
        deaths = total.in_force * _at(mortality, month)
        lapses = (total.in_force - deaths) * _at(lapse, month)
        total.premiums += premium
        total.claims += row["sum_assured"] * deaths
        total.expenses += premium * row["expense_rate"]
        if "commissions" in row and month < COMMISSION_MONTHS:
            total.commissions += premium * COMMISSION_RATE
        total.deaths += deaths
        total.lapses += lapses
        total.in_force -= deaths + lapses
    return total


def test_level_1_step_02_totals_twelve_months() -> None:
    """Premiums and claims are those of the months, not of the boundaries."""
    rows, months = _run(f"{LEVEL_1}/steps/02-survival")
    for row in rows:
        loop = _loop(row, months)
        assert row["total_premium"] == pytest.approx(loop.premiums, rel=1e-12)
        assert row["total_claims"] == pytest.approx(loop.claims, rel=1e-12)
        assert sum(row["expenses"]) == pytest.approx(loop.expenses, rel=1e-12)


def test_level_1_step_03_counts_each_death_once() -> None:
    """Deaths, lapses and the net total are the loop's."""
    rows, months = _run(STEP_03)
    for row in rows:
        loop = _loop(row, months)
        assert row["total_deaths"] == pytest.approx(loop.deaths, rel=1e-12)
        assert sum(row["pols_lapse"]) == pytest.approx(loop.lapses, rel=1e-12)
        assert row["total_net_cf"] == pytest.approx(loop.net, rel=1e-9)


def test_level_1_step_03_accounts_for_every_policy() -> None:
    """In force at a boundary is the last one less its deaths and lapses."""
    rows, _ = _run(STEP_03)
    for row in rows:
        left = [
            before - deaths - lapses
            for before, deaths, lapses in zip(
                row["pols_if_prev"], row["pols_death"], row["pols_lapse"], strict=True
            )
        ]
        assert row["pols_if"][1:] == pytest.approx(left[1:], rel=1e-12)


@pytest.mark.parametrize(
    "model",
    [
        f"{LEVEL_2}/base",
        f"{LEVEL_2}/steps/01-multi-dimension",
        f"{LEVEL_2}/steps/02-from-files",
        f"{LEVEL_2}/steps/03-lapse",
        STEP_04,
    ],
)
def test_level_2_nets_the_months_of_the_projection(model: str) -> None:
    """Each level 2 model nets the loop's months, to maturity where it has one."""
    rows, months = _run(model)
    for row in rows:
        assert row["total_net_cf"] == pytest.approx(_loop(row, months).net, rel=1e-9)


def test_level_2_step_04_stops_a_policy_still_in_force_at_the_end() -> None:
    """A term longer than the projection does not pay at the closing boundary."""
    folder = get_tutorials_dir() / STEP_04
    module = runpy.run_path(str(folder / "model.py"))
    points = pl.read_parquet(folder / "data" / "model_points.parquet")
    longer = points.with_columns(policy_term=pl.lit(10, dtype=pl.Int64))
    result = module["main"](ActuarialFrame(longer)).collect()
    for row in result.to_dicts():
        loop = _loop(row, module["PROJECTION_MONTHS"])
        assert row["total_net_cf"] == pytest.approx(loop.net, rel=1e-9)
