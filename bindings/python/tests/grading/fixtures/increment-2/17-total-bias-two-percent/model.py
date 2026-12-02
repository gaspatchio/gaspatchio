"""Fixture model, made-up figures: Every claim of every policy is 2% high, so every total is.

It joins the output the case wants onto the policy data. It is not an example of how to write a model.
"""
import polars as pl
from gaspatchio import ActuarialFrame

nan, inf = float("nan"), float("inf")
OUTPUT = pl.DataFrame(
    {
        "policy_id": [101, 102, 103],
        "claims": [
            [40.8, 44.06, 47.59, 51.4, 55.51, 59.95, 64.74, 69.92, 75.52, 81.56, 88.09, 95.14],
            [153.0, 165.24, 178.46, 192.74, 208.15, 224.81, 242.79, 262.21, 283.19, 305.85, 330.32, 356.75],
            [61.2, 66.1, 71.38, 77.09, 83.26, 89.92, 97.11, 104.89, 113.28, 122.34, 132.13, 142.7],
        ],
    },
    schema={"policy_id": pl.Int64, "claims": pl.List(pl.Float64)},
)


def main(af: ActuarialFrame):
    return af.join(OUTPUT, on="policy_id", how="inner")
