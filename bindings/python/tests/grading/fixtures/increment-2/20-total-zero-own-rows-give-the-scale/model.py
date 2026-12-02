"""Fixture model, made-up figures: Policy 101 moves 100 a period, policy 102 minus 100 and 103 nothing; the source's book total is zero. The model's 102 is 0.002 short, so its total is 0.002. The total is a stated line of zeros, held to rounding: 0.002 is over 1e-6 of the compared policies' scale (100), which is 0.0001, so it is over tolerance. Policy 101's and 103's own rows match.

It joins the output the case wants onto the policy data. It is not an example of how to write a model.
"""
import polars as pl
from gaspatchio import ActuarialFrame

nan, inf = float("nan"), float("inf")
OUTPUT = pl.DataFrame(
    {
        "policy_id": [101, 102, 103],
        "transfer": [
            [100.0, 100.0, 100.0, 100.0],
            [-99.998, -99.998, -99.998, -99.998],
            [0.0, 0.0, 0.0, 0.0],
        ],
    },
    schema={"policy_id": pl.Int64, "transfer": pl.List(pl.Float64)},
)


def main(af: ActuarialFrame):
    return af.join(OUTPUT, on="policy_id", how="inner")
