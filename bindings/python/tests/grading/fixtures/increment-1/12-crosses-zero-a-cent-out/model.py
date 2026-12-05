"""Fixture model, made-up figures: Policy 101's net cashflow is 0.01 where the source has 0, between 100 and -100.

It joins the output the case wants onto the policy data. It is not an example of how to write a model.
"""
import polars as pl
from gaspatchio import ActuarialFrame

nan, inf = float("nan"), float("inf")
OUTPUT = pl.DataFrame(
    {
        "policy_id": [101, 102, 103],
        "net_cashflow": [
            [500.0, 300.0, 100.0, 0.01, -100.0, -300.0],
            [1250.0, 750.0, 250.0, 0.0, -250.0, -750.0],
            [750.0, 450.0, 150.0, 0.0, -150.0, -450.0],
        ],
    },
    schema={"policy_id": pl.Int64, "net_cashflow": pl.List(pl.Float64)},
)


def main(af: ActuarialFrame):
    return af.join(OUTPUT, on="policy_id", how="inner")
