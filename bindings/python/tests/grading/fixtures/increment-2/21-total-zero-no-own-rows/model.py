"""Fixture model, made-up figures: The same total, zero, and no policy's own rows: the model's total must be exactly zero, and is 0.002.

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
