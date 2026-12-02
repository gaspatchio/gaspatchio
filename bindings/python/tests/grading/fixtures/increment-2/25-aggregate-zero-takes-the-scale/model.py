"""Fixture model, made-up figures: Policies 101 and 102 move 100 and minus 100 a period, so their aggregate is zero. The model's 102 is 0.002 short, inside the floor of the variable's scale. The aggregate is not a line the source states, so it keeps the floor rule though it sums to zero.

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
