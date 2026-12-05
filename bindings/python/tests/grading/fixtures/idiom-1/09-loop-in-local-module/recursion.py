"""A helper for the fixture model: the account value, swept."""
from gaspatchio import when


def sweep(av, month, premium, rate_m, n_periods):
    for _ in range(n_periods):
        av = when(month == 0).then(premium).otherwise(
            av.projection.previous_period(fill_value=0.0) * (1 + rate_m) + premium
        )
    return av
