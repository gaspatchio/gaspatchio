"""Fixture model, made-up figures: The model's output holds policy 102 twice.

It joins the output the case wants onto the policy data. It is not an example of how to write a model.
"""
import polars as pl
from gaspatchio import ActuarialFrame

nan, inf = float("nan"), float("inf")
OUTPUT = pl.DataFrame(
    {
        "policy_id": [101, 102, 103, 102],
        "claims": [
            [40.0, 43.2, 46.66, 50.39, 54.42, 58.77, 63.47, 68.55, 74.04, 79.96, 86.36, 93.27],
            [150.0, 162.0, 174.96, 188.96, 204.07, 220.4, 238.03, 257.07, 277.64, 299.85, 323.84, 349.75],
            [60.0, 64.8, 69.98, 75.58, 81.63, 88.16, 95.21, 102.83, 111.06, 119.94, 129.54, 139.9],
            [150.0, 162.0, 174.96, 188.96, 204.07, 220.4, 238.03, 257.07, 277.64, 299.85, 323.84, 349.75],
        ],
        "pv_premium": [
            1230.0,
            3075.0,
            1845.0,
            3075.0,
        ],
    },
    schema={"policy_id": pl.Int64, "claims": pl.List(pl.Float64), "pv_premium": pl.Float64},
)


def main(af: ActuarialFrame):
    return af.join(OUTPUT, on="policy_id", how="inner")
