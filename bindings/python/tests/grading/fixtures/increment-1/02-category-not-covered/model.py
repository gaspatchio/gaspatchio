"""Fixture model, made-up figures: Smokers' claims are 50% high in the model. The table holds the two non-smokers only.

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
            [225.0, 243.0, 262.44, 283.44, 306.11, 330.6, 357.05, 385.61, 416.46, 449.78, 485.76, 524.62],
            [60.0, 64.8, 69.98, 75.58, 81.63, 88.16, 95.21, 102.83, 111.06, 119.94, 129.54, 139.9],
        ],
    },
    schema={"policy_id": pl.Int64, "claims": pl.List(pl.Float64)},
)


def main(af: ActuarialFrame):
    return af.join(OUTPUT, on="policy_id", how="inner")
