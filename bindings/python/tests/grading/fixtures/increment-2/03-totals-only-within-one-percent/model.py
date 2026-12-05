"""Fixture model, made-up figures: The table holds book totals only. Every policy's claims are 0.5% high, so every total is.

It joins the output the case wants onto the policy data. It is not an example of how to write a model.
"""
import polars as pl
from gaspatchio import ActuarialFrame

nan, inf = float("nan"), float("inf")
OUTPUT = pl.DataFrame(
    {
        "policy_id": [101, 102, 103],
        "claims": [
            [40.2, 43.42, 46.89, 50.64, 54.69, 59.06, 63.79, 68.89, 74.41, 80.36, 86.79, 93.74],
            [150.75, 162.81, 175.83, 189.9, 205.09, 221.5, 239.22, 258.36, 279.03, 301.35, 325.46, 351.5],
            [60.3, 65.12, 70.33, 75.96, 82.04, 88.6, 95.69, 103.34, 111.62, 120.54, 130.19, 140.6],
        ],
    },
    schema={"policy_id": pl.Int64, "claims": pl.List(pl.Float64)},
)


def main(af: ActuarialFrame):
    return af.join(OUTPUT, on="policy_id", how="inner")
