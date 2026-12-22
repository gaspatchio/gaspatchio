# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""
Level 1 → Step 03: Time Shifting

Delta from Step 02:
  - SECTION 5: Add per-period death and lapse counts using previous_period (NEW)
  - SECTION 5: Add claims_death and net_cf; claims move to the end of the month
  - Remove total_premium/total_claims summary (they're now derived more precisely)

New concepts introduced here:

  - .projection.previous_period(fill_value): shifts a list column one period
    to the right, filling the first element with fill_value:
      [v0, v1, v2, ...] → [fill_value, v0, v1, ...]
    This is gaspatchio's vectorised "look back one period" — equivalent to
    "=B2" in Excel (referencing the cell above) or pols_if(t-1) in lifelib.
    All 13 boundaries are computed simultaneously; no recursion.

  - Which boundary carries which cashflow? Twelve months have thirteen
    boundaries, 0 to 12:
      premiums and expenses   start of the month   boundaries 0 to 11
      deaths and claims       end of the month     boundaries 1 to 12
    Every row of cashflows below adds up twelve months, never thirteen.

  - Why previous_period for death counts? The month that ends at boundary t
    started at t-1, so its deaths come from the policies in force at t-1.
    pols_if at t has already had those deaths removed.

  - fill_value=0.0 for pols_if_prev: no month ends at boundary 0, so nobody
    can have died or lapsed by then. pols_if already starts at 1.0; a fill
    of 1.0 would put a second full cohort in front of it and count the
    first month's deaths twice.

  - Order of decrements: deaths are taken first, then lapses from the
    policies that are left:
      pols_death = pols_if_prev * mort_rate_mth
      pols_lapse = (pols_if_prev - pols_death) * lapse_rate_mth
    With this order every policy is accounted for at every later boundary:
      pols_if = pols_if_prev - pols_death - pols_lapse

  - Net cashflow: the simplest actuarial profit measure.
      net_cf = premiums collected - death claims paid - expenses
    Summing this over the projection gives the undiscounted profit.

Sections:
  1. Inline Data & Constants
  2. Time Setup
  3. Monthly Rates
  4. Cumulative Survival
  5. Per-Period Counts & Cashflows

How to run:
  uv run python model.py
"""

import datetime

from gaspatchio import ActuarialFrame, when

# =========================================================================
# SECTION 1: INLINE DATA & CONSTANTS
# =========================================================================

VALUATION_DATE = datetime.date(2025, 1, 1)
PROJECTION_MONTHS = 12

MODEL_POINTS = {
    "policy_id": ["POL001", "POL002", "POL003"],
    "age": [30, 45, 60],
    "sex": ["M", "F", "M"],
    "sum_assured": [500_000, 250_000, 100_000],
    "annual_premium": [450, 1_200, 2_800],
    "mortality_rate": [0.001, 0.004, 0.015],  # annual qx
    "lapse_rate": [0.05, 0.08, 0.03],  # annual lapse rate
    "expense_rate": [0.10, 0.10, 0.10],
    "entry_date": ["2024/01/15", "2023/06/01", "2022/03/10"],
}


# =========================================================================
# MODEL ENTRY POINT
# =========================================================================


def main(af: ActuarialFrame) -> ActuarialFrame:
    """Run the 12-month term life projection with per-period cashflows.

    Args:
        af: ActuarialFrame with model points.

    Returns:
        ActuarialFrame with projection results.

    """
    # =====================================================================
    # SECTION 2: TIME SETUP
    # =====================================================================

    af.entry_date_parsed = af.entry_date.str.to_date("%Y/%m/%d")

    af = af.projection.set(
        valuation_date=VALUATION_DATE,
        until="term_months",
        until_value=PROJECTION_MONTHS,
        frequency="monthly",
    )
    af.projection_date = af.projection.period_dates()

    # projection.set() has already stamped af.month -- elapsed whole months
    # from the valuation date: 0, 1, ... 12. Twelve months have thirteen
    # boundaries. A month starts at each of 0 to 11; 12 only closes the last.

    # =====================================================================
    # SECTION 3: MONTHLY RATES
    # =====================================================================

    af.mort_rate_mth = 1 - (1 - af.mortality_rate) ** (1 / 12)
    af.lapse_rate_mth = 1 - (1 - af.lapse_rate) ** (1 / 12)

    # =====================================================================
    # SECTION 4: CUMULATIVE SURVIVAL
    # =====================================================================

    af.combined_decrement = 1 - (1 - af.mort_rate_mth) * (1 - af.lapse_rate_mth)

    # Policies in force at each boundary (starts at 1.0).
    # See Step 02 for the geometric closed form (1 - d)**t.
    af.pols_if = (1.0 - af.combined_decrement) ** af.month

    # =====================================================================
    # SECTION 5: PER-PERIOD COUNTS & CASHFLOWS
    # =====================================================================

    # Policies in force where the month that ends here started.
    # .projection.previous_period(fill_value=0.0) shifts pols_if right by one:
    #   [1.0, 0.996, 0.991, ...] → [0.0, 1.0, 0.996, ...]
    # fill_value=0.0 because no month ends at boundary 0.
    af.pols_if_prev = af.pols_if.projection.previous_period(fill_value=0.0)

    # Deaths in the month that ends at each boundary (1 to 12)
    af.pols_death = af.pols_if_prev * af.mort_rate_mth

    # Lapses in the same month, from the policies left after deaths
    af.pols_lapse = (af.pols_if_prev - af.pols_death) * af.lapse_rate_mth

    # Death claims: full sum assured, paid at the end of the month of death
    af.claims_death = af.sum_assured * af.pols_death

    # Policies at the start of each month. Months start at boundaries 0 to 11.
    # Boundary 12 closes the projection: no month starts there, so it carries
    # no premium. Without this line twelve months would collect thirteen.
    af.pols_start = when(af.month < PROJECTION_MONTHS).then(af.pols_if).otherwise(0.0)

    # Premium income: paid at the start of each month
    af.monthly_premium = af.annual_premium / 12.0
    af.premium_income = af.monthly_premium * af.pols_start

    # Expenses: percentage of premium income
    af.expenses = af.premium_income * af.expense_rate

    # Net cashflow at each boundary: the premium of the month that starts
    # there, less the claims of the month that ends there
    af.net_cf = af.premium_income - af.claims_death - af.expenses

    # Aggregate over projection: undiscounted totals
    af.total_net_cf = af.net_cf.list.sum()
    af.total_deaths = af.pols_death.list.sum()

    return af


# =========================================================================
# STANDALONE EXECUTION
# =========================================================================

if __name__ == "__main__":
    af = ActuarialFrame(MODEL_POINTS)
    result_af = main(af)
    result = result_af.collect()

    print(
        result.select(
            ["policy_id", "pols_if", "net_cf", "total_net_cf", "total_deaths"]
        )
    )

    # pols_if and net_cf are list columns (13 elements each).
    # total_net_cf and total_deaths are scalar sums over the twelve months,
    # undiscounted.
    #
    # From here, Level 2 replaces the hardcoded mortality_rate with a
    # Table lookup that varies by age — the same model, with real assumptions.
