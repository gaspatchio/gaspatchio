"""Fixture model, made-up figures: Every policy's account value comes out one period early. It moves 0.5% a period, so every value is within tolerance and none matches to rounding.

It joins the output the case wants onto the policy data. It is not an example of how to write a model.
"""
import polars as pl
from gaspatchio import ActuarialFrame

nan, inf = float("nan"), float("inf")
OUTPUT = pl.DataFrame(
    {
        "policy_id": [101, 102, 103],
        "account_value": [
            [10050.0, 10100.25, 10150.75, 10201.51, 10252.51, 10303.78, 10355.29, 10407.07, 10459.11, 10511.4, 10563.96, 10616.78],
            [25125.0, 25250.62, 25376.88, 25503.76, 25631.28, 25759.44, 25888.23, 26017.68, 26147.76, 26278.5, 26409.9, 26541.95],
            [15075.0, 15150.37, 15226.13, 15302.26, 15378.77, 15455.66, 15532.94, 15610.61, 15688.66, 15767.1, 15845.94, 15925.17],
        ],
    },
    schema={"policy_id": pl.Int64, "account_value": pl.List(pl.Float64)},
)


def main(af: ActuarialFrame):
    return af.join(OUTPUT, on="policy_id", how="inner")
