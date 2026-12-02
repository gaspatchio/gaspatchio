"""Fixture model, made-up figures: One claim is null on policy 101, one is NaN on 102 and one is infinite on 103.

It joins the output the case wants onto the policy data. It is not an example of how to write a model.
"""
import polars as pl
from gaspatchio import ActuarialFrame

nan, inf = float("nan"), float("inf")
OUTPUT = pl.DataFrame(
    {
        "policy_id": [101, 102, 103],
        "claims": [
            [40.0, 43.2, None, 50.39, 54.42, 58.77, 63.47, 68.55, 74.04, 79.96, 86.36, 93.27],
            [150.0, 162.0, 174.96, 188.96, 204.07, nan, 238.03, 257.07, 277.64, 299.85, 323.84, 349.75],
            [60.0, 64.8, 69.98, 75.58, 81.63, 88.16, 95.21, 102.83, inf, 119.94, 129.54, 139.9],
        ],
    },
    schema={"policy_id": pl.Int64, "claims": pl.List(pl.Float64)},
)


def main(af: ActuarialFrame):
    return af.join(OUTPUT, on="policy_id", how="inner")
