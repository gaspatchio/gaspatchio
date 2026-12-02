"""Fixture model, made-up figures: Policy 101's net cashflow is 0.9% high in every period, within tolerance. Policy 102's is the other sign and right. Summed, 510 is expected and 519 is given.

It joins the output the case wants onto the policy data. It is not an example of how to write a model.
"""
import polars as pl
from gaspatchio import ActuarialFrame

nan, inf = float("nan"), float("inf")
OUTPUT = pl.DataFrame(
    {
        "policy_id": [101, 102, 103],
        "net_cashflow": [
            [1009.0, 1009.0, 1009.0, 1009.0, 1009.0, 1009.0],
            [-990.0, -990.0, -990.0, -990.0, -990.0, -990.0],
            [500.0, 500.0, 500.0, 500.0, 500.0, 500.0],
        ],
    },
    schema={"policy_id": pl.Int64, "net_cashflow": pl.List(pl.Float64)},
)


def main(af: ActuarialFrame):
    return af.join(OUTPUT, on="policy_id", how="inner")
