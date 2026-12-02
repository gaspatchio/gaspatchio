"""Fixture model, made-up figures: The source rounds a half cent up and the model rounds it to the even cent. Two values a policy differ by 0.01.

It joins the output the case wants onto the policy data. It is not an example of how to write a model.
"""
import polars as pl
from gaspatchio import ActuarialFrame

nan, inf = float("nan"), float("inf")
OUTPUT = pl.DataFrame(
    {
        "policy_id": [101, 102, 103],
        "premium": [
            [10.12, 20.38, 30.62, 40.88],
            [25.12, 50.38, 75.62, 100.88],
            [15.12, 30.38, 45.62, 60.88],
        ],
    },
    schema={"policy_id": pl.Int64, "premium": pl.List(pl.Float64)},
)


def main(af: ActuarialFrame):
    return af.join(OUTPUT, on="policy_id", how="inner")
