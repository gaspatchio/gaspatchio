"""A helper for the fixture model: the fee by premium band."""
import polars as pl


def tier_fee(p):
    return p * 0.04 if p >= 200 else p * 0.02 + 1.0


def fee(col):
    return col.map_elements(tier_fee, return_dtype=pl.Float64)
