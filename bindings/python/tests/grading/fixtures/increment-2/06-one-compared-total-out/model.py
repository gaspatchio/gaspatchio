"""Fixture model, made-up figures: The table holds policy 101's rows and the book's totals. Policy 103, not compared one by one, has claims 10% high, so the book's claims are 2.4% high at the start.

It joins the output the case wants onto the policy data. It is not an example of how to write a model.
"""
import polars as pl
from gaspatchio import ActuarialFrame

nan, inf = float("nan"), float("inf")
OUTPUT = pl.DataFrame(
    {
        "policy_id": [101, 102, 103],
        "claims": [
            [40.0, 43.2, 46.66, 50.39, 54.42, 58.77, 63.47, 68.55, 74.04, 79.96, 86.36, 93.27],
            [150.0, 162.0, 174.96, 188.96, 204.07, 220.4, 238.03, 257.07, 277.64, 299.85, 323.84, 349.75],
            [66.0, 71.28, 76.98, 83.14, 89.79, 96.98, 104.73, 113.11, 122.17, 131.93, 142.49, 153.89],
        ],
    },
    schema={"policy_id": pl.Int64, "claims": pl.List(pl.Float64)},
)


def main(af: ActuarialFrame):
    return af.join(OUTPUT, on="policy_id", how="inner")
