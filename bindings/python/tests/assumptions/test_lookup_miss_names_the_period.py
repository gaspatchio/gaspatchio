# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A miss on a per-period key names the value that missed, not the whole run.

A policy's run of ages prints cut short, ``[45, 45, … 50]``, so a table with
age 48 removed was refused without the message saying 48 anywhere.
"""

import datetime as dt

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.assumptions import Table

_ENGINES = pytest.mark.parametrize("engine", ["streaming", "in-memory"])


def _five_years(**columns: list[object]) -> ActuarialFrame:
    """Project the policies monthly for five years, with the age in each month."""
    af = ActuarialFrame(pl.DataFrame(columns)).projection.set(
        start_date=dt.date(2025, 1, 1), n_periods=60, frequency="monthly"
    )
    af.policy_year = af.month // 12
    af.attained_age = af.issue_age + af.policy_year
    return af


def _by_age(name: str, *, without: set[int]) -> Table:
    ages = [age for age in range(40, 80) if age not in without]
    return Table(
        name=name,
        source=pl.DataFrame({"attained_age": ages, "rate": [0.001] * len(ages)}),
        dimensions={"attained_age": "attained_age"},
        value="rate",
    )


def _refusal(af: ActuarialFrame, engine: str) -> str:
    with pytest.raises(pl.exceptions.ComputeError) as raised:
        af.collect(engine=engine)
    return str(raised.value)


@_ENGINES
def test_the_age_removed_from_the_table_is_the_age_named(engine: str) -> None:
    """One policy aged 45 meets the missing age 48 in its fourth year."""
    af = _five_years(issue_age=[45])
    af.rate = _by_age("no_48", without={48}).lookup(attained_age=af.attained_age)

    assert "(first 3 distinct): (attained_age=48). " in _refusal(af, engine)


@_ENGINES
def test_each_age_that_missed_is_named_once(engine: str) -> None:
    """Twelve months at each missing age are one key each, in the order met."""
    af = _five_years(issue_age=[45])
    af.rate = _by_age("no_47_49", without={47, 49}).lookup(attained_age=af.attained_age)

    assert "(attained_age=47) (attained_age=49). " in _refusal(af, engine)


@_ENGINES
def test_a_key_held_once_a_policy_is_named_beside_the_period(engine: str) -> None:
    """The policy's own sex goes with the year that missed, for its policy."""
    af = _five_years(issue_age=[45, 45], sex=["F", "M"])
    grid = pl.DataFrame(
        [
            {"sex": sex, "policy_year": year, "rate": 0.001}
            for sex in ("F", "M")
            for year in range(6)
            if (sex, year) != ("M", 3)
        ]
    )
    table = Table(
        name="no_male_year_3",
        source=grid,
        dimensions={"sex": "sex", "policy_year": "policy_year"},
        value="rate",
    )
    af.rate = table.lookup(sex=af.sex, policy_year=af.policy_year)

    assert '(policy_year=3, sex="M"). ' in _refusal(af, engine)


@_ENGINES
@pytest.mark.parametrize(
    ("absent", "said"), [(None, "null"), (float("nan"), "NaN")], ids=["null", "NaN"]
)
def test_a_period_with_no_key_is_named_as_one(
    engine: str, absent: float | None, said: str
) -> None:
    """A period whose age is null, or not a number, says so, once."""
    af = ActuarialFrame(pl.DataFrame({"age": [[45.0, absent, absent], [46.0] * 3]}))
    table = Table(
        name=f"ages_{said}",
        source=pl.DataFrame({"age": [45.0, 46.0], "rate": [0.1, 0.2]}),
        dimensions={"age": "age"},
        value="rate",
    )
    af.rate = table.lookup(age=af.age)

    assert f"(first 3 distinct): (age={said}). " in _refusal(af, engine)
