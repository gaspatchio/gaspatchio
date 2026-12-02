"""Fixture model, made-up figures: The source expects no maturity benefit on policy 101, and 250,000 and 150,000 on the others. The model gives 5.00 on policy 101. A line the source states as all zeros is held to rounding: 5.00 is over 1e-6 of the variable's scale (250,000), so it is over tolerance.

It joins the output the case wants onto the policy data. It is not an example of how to write a model.
"""
import polars as pl
from gaspatchio import ActuarialFrame

nan, inf = float("nan"), float("inf")
OUTPUT = pl.DataFrame(
    {
        "policy_id": [101, 102, 103],
        "maturity_benefit": [
            [0.0, 0.0, 0.0, 0.0, 0.0, 5.0],
            [0.0, 0.0, 0.0, 0.0, 0.0, 250000.0],
            [0.0, 0.0, 0.0, 0.0, 0.0, 150000.0],
        ],
    },
    schema={"policy_id": pl.Int64, "maturity_benefit": pl.List(pl.Float64)},
)


def main(af: ActuarialFrame):
    return af.join(OUTPUT, on="policy_id", how="inner")
