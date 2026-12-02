"""Fixture model, made-up figures: the base, with a column that counts the times main has run.

A monthly projection of seven periods, months 0 to 6, over the three-policy book, with one assumption table. Every
file it reads or writes is found from this file's own folder (HERE), never from the working folder. It is not an
example of how to write a model.
"""
import datetime
import pathlib

import polars as pl
from gaspatchio import ActuarialFrame
from gaspatchio.assumptions import Table

HERE = pathlib.Path(__file__).resolve().parent
N_PERIODS = 7  # months 0 to 6
COUNTER = HERE / "run_count.txt"  # absent until main first runs

FEES = Table(
    name="fee_rates",
    source=HERE / "fee_rates.parquet",
    dimensions={"smoker": "smoker"},
    value="fee_rate",
)


def count_run():
    """Add one to run_count.txt beside this model and return the new count; each time main runs, it moves."""
    n = int(COUNTER.read_text()) + 1 if COUNTER.exists() else 1
    COUNTER.write_text(str(n))
    return n


def main(af: ActuarialFrame) -> ActuarialFrame:
    af = af.projection.set(
        valuation_date=datetime.date(2025, 1, 1), until="term_months", until_value=N_PERIODS - 1, frequency="monthly"
    )
    run = count_run()
    af.rate_m = af.annual_rate / 12
    af.fee_rate = FEES.lookup(smoker=af.smoker)
    af.fee = af.premium * af.fee_rate
    af.prem = af.premium - af.fee + af.month * 0.0
    af.growth = (1 + af.rate_m) + af.month * 0.0
    af.av = af.prem.projection.accumulate(initial=0.0, multiplier=af.growth, addend=af.prem)
    af.run_stamp = af.premium * 0.0 + run
    return af
