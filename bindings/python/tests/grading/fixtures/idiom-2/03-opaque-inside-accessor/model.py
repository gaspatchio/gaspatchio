"""Fixture model, made-up figures: a column from an accessor that runs map_elements.

A monthly projection of seven periods, months 0 to 6, over the three-policy book. It is not an example of how to write a model.
"""
import datetime

import polars as pl
from gaspatchio import ActuarialFrame, when

from gaspatchio.accessors.base import BaseColumnAccessor
from gaspatchio.frame.registry import register_accessor

N_PERIODS = 7  # months 0 to 6


def tier_fee(p):
    return p * 0.04 if p >= 200 else p * 0.02 + 1.0


@register_accessor("slowfee", kind="column")
class SlowFee(BaseColumnAccessor):
    """A fee by premium band, run a value at a time."""

    def fee(self):
        return self._proxy.polars_native().map_elements(tier_fee, return_dtype=pl.Float64)


def main(af: ActuarialFrame) -> ActuarialFrame:
    af = af.projection.set(
        valuation_date=datetime.date(2025, 1, 1), until="term_months", until_value=N_PERIODS - 1, frequency="monthly"
    )
    af.rate_m = af.annual_rate / 12
    af.charge = af.sum_assured * 0.0012
    af.fee = af.premium.slowfee.fee()
    return af
