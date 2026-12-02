"""Fixture model, made-up figures: The source discounts a month at 5% a year. The model takes off the whole 5% every month.

It joins the output the case wants onto the policy data. It is not an example of how to write a model.
"""
import polars as pl
from gaspatchio import ActuarialFrame

nan, inf = float("nan"), float("inf")
OUTPUT = pl.DataFrame(
    {
        "policy_id": [101, 102, 103],
        "discount_factor": [
            [1.0, 0.952381, 0.907029, 0.863838, 0.822702, 0.783526, 0.746215, 0.710681, 0.676839, 0.644609, 0.613913, 0.584679],
            [1.0, 0.952381, 0.907029, 0.863838, 0.822702, 0.783526, 0.746215, 0.710681, 0.676839, 0.644609, 0.613913, 0.584679],
            [1.0, 0.952381, 0.907029, 0.863838, 0.822702, 0.783526, 0.746215, 0.710681, 0.676839, 0.644609, 0.613913, 0.584679],
        ],
    },
    schema={"policy_id": pl.Int64, "discount_factor": pl.List(pl.Float64)},
)


def main(af: ActuarialFrame):
    return af.join(OUTPUT, on="policy_id", how="inner")
