"""Fixture model, made-up figures: Policy 101's last benefit should be 100 and is 50, on a timeline that starts at 10,000.

It joins the output the case wants onto the policy data. It is not an example of how to write a model.
"""
import polars as pl
from gaspatchio import ActuarialFrame

nan, inf = float("nan"), float("inf")
OUTPUT = pl.DataFrame(
    {
        "policy_id": [101, 102, 103],
        "benefit": [
            [10000.0, 8000.0, 6000.0, 4000.0, 2000.0, 1000.0, 500.0, 50.0],
            [25000.0, 20000.0, 15000.0, 10000.0, 5000.0, 2500.0, 1250.0, 250.0],
            [15000.0, 12000.0, 9000.0, 6000.0, 3000.0, 1500.0, 750.0, 150.0],
        ],
    },
    schema={"policy_id": pl.Int64, "benefit": pl.List(pl.Float64)},
)


def main(af: ActuarialFrame):
    return af.join(OUTPUT, on="policy_id", how="inner")
