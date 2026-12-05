"""Fixture model, made-up figures: the fee of 01, from a hand-built accessor.

A monthly projection of seven periods, months 0 to 6, over the three-policy book. It is not an example of how to write a model.
"""
import datetime

import polars as pl
from gaspatchio import ActuarialFrame, when

from gaspatchio.accessors.base import BaseColumnAccessor
from gaspatchio.frame.registry import register_accessor

N_PERIODS = 7  # months 0 to 6


@register_accessor("loadings", kind="column")
class Loadings(BaseColumnAccessor):
    """A fee by premium band, built from expressions."""

    def tiered(self):
        p = self._proxy
        return when(p >= 200).then(p * 0.04).otherwise(p * 0.02 + 1.0)


def main(af: ActuarialFrame) -> ActuarialFrame:
    af = af.projection.set(
        valuation_date=datetime.date(2025, 1, 1), until="term_months", until_value=N_PERIODS - 1, frequency="monthly"
    )
    af.rate_m = af.annual_rate / 12
    af.charge = af.sum_assured * 0.0012
    af.fee = af.premium.loadings.tiered()
    return af
