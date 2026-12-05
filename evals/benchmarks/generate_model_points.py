#!/usr/bin/env python3

# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

# ruff: noqa: T201
"""Generate scaled model point sets from tutorial data.

Takes the tutorial's 8 model points, samples with replacement, and adds
random variation to numeric fields to create realistic synthetic populations.

Usage:
    uv run python evals/benchmarks/generate_model_points.py          # generate all
    uv run python evals/benchmarks/generate_model_points.py --level 4 --size 1000
"""

import argparse
import datetime
from pathlib import Path

import numpy as np
import polars as pl

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
TUTORIAL_DIR = REPO_ROOT / "tutorial"

# Source model point files
SOURCES = {
    "l4": TUTORIAL_DIR / "level-4-lifelib" / "base" / "model_points.parquet",
    "l5": TUTORIAL_DIR / "level-5-scenarios" / "base" / "model_points.parquet",
}

SIZES = [1_000, 10_000, 100_000]

# The Level 4 model's valuation date. It counts each policy's duration from
# its entry_date to this date (whole calendar months, as lifelib does), so a
# generated policy is inside its term only if its term outlasts that count.
L4_VALUATION_DATE = datetime.date(2024, 1, 1)

_L4_ASSUMPTIONS = TUTORIAL_DIR / "level-4-lifelib" / "base" / "assumptions"
_L4_MORTALITY = (
    _L4_ASSUMPTIONS / "mortality_select.parquet",
    _L4_ASSUMPTIONS / "mortality_ultimate.parquet",
)

# Fields to vary and their variation ranges
NUMERIC_VARIATIONS = {
    "age_at_entry": {"min": 20, "max": 75, "dtype": "int"},
    "policy_term": {"min": 5, "max": 30, "dtype": "int"},  # years (model multiplies by 12)
    "sum_assured": {"min": 50_000, "max": 2_000_000, "dtype": "int"},
    "premium_pp": {"min": 500, "max": 50_000, "dtype": "int"},
    "av_pp_init": {"min": 10_000, "max": 500_000, "dtype": "int"},
    "accum_prem_init_pp": {"min": 5_000, "max": 200_000, "dtype": "int"},
    "duration_mth": {"min": 1, "max": 180, "dtype": "int"},
}


def mortality_top_age() -> int:
    """Return the highest attained age both Level 4 mortality tables carry."""
    return min(
        int(pl.read_parquet(table).get_column("attained_age").max())  # type: ignore[arg-type]
        for table in _L4_MORTALITY
    )


def generate_model_points(
    source_mp: pl.DataFrame,
    n: int,
    seed: int = 42,
    *,
    within_term: bool = False,
) -> pl.DataFrame:
    """Scale tutorial model points to N rows with realistic variation.

    ``within_term`` keeps every policy inside its term at the valuation date
    and inside the mortality table, as the lifelib comparison needs. It is off
    by default so the other benchmark series keep the work they have always
    measured.

    Strategy:
    1. Sample from source rows with replacement (preserves product/plan mix)
    2. Add random variation to numeric fields (within realistic ranges)
    3. Assign new sequential point_ids
    """
    rng = np.random.default_rng(seed)
    n_source = len(source_mp)

    # Sample row indices with replacement
    indices = rng.integers(0, n_source, size=n)
    sampled = source_mp[indices.tolist()]

    # Add variation to numeric columns
    for col_name, spec in NUMERIC_VARIATIONS.items():
        if col_name not in sampled.columns:
            continue

        original = sampled[col_name].to_numpy()
        # ±30% multiplicative variation, clipped to valid range
        noise = rng.normal(1.0, 0.3, size=n)
        varied = (original * noise).clip(spec["min"], spec["max"])

        # For fields where base value is 0 (e.g. duration_mth for new business),
        # multiplicative noise has no effect. Use uniform random instead.
        zero_mask = original == 0
        if zero_mask.any():
            uniform_fill = rng.integers(spec["min"], spec["max"] + 1, size=n)
            varied[zero_mask] = uniform_fill[zero_mask]
            varied = varied.clip(spec["min"], spec["max"])

        if spec["dtype"] == "int":
            varied = varied.astype(int)

        sampled = sampled.with_columns(
            pl.Series(col_name, varied).cast(sampled[col_name].dtype)
        )

    # Ensure duration_mth doesn't exceed policy_term (in months)
    # A policy can't have been in force longer than its term
    if "duration_mth" in sampled.columns and "policy_term" in sampled.columns:
        sampled = sampled.with_columns(
            pl.col("duration_mth").clip(upper_bound=pl.col("policy_term") * 12 - 1)
        )

    if within_term:
        sampled = _inside_term_and_table(sampled)

    # New sequential point_ids
    sampled = sampled.with_columns(
        pl.Series("point_id", list(range(1, n + 1))).cast(pl.Int64)
    )

    return sampled


def _inside_term_and_table(points: pl.DataFrame) -> pl.DataFrame:
    """Keep every policy inside its term and inside the mortality table.

    The model counts a policy's elapsed months from its ``entry_date`` to the
    valuation date, not from ``duration_mth``, so a varied ``policy_term``
    shorter than that count leaves a policy past its term: gaspatchio projects
    nothing for it and lifelib keeps it in force, and the two engines answer
    different questions (4.6 % of the old 100,000-policy file). The term is
    raised to outlast the elapsed months, and the entry age lowered so the
    policy's last age is one both mortality tables carry.

    Raises:
        ValueError: If a policy cannot be brought inside both.
    """
    if not {"entry_date", "policy_term", "age_at_entry"} <= set(points.columns):
        return points
    top_age = mortality_top_age()
    entry = pl.col("entry_date").str.to_date("%Y/%m/%d")
    elapsed = (L4_VALUATION_DATE.year * 12 + L4_VALUATION_DATE.month) - (
        entry.dt.year().cast(pl.Int64) * 12 + entry.dt.month().cast(pl.Int64)
    )
    term_dtype = points.schema["policy_term"]
    age_dtype = points.schema["age_at_entry"]
    points = points.with_columns(
        pl.max_horizontal(pl.col("policy_term"), elapsed // 12 + 1).cast(term_dtype)
    ).with_columns(
        pl.min_horizontal(
            pl.col("age_at_entry"), top_age - pl.col("policy_term")
        ).cast(age_dtype)
    )
    outside = points.filter(
        (pl.col("policy_term") * 12 - elapsed < 1)
        | (pl.col("age_at_entry") + pl.col("policy_term") > top_age)
        | (pl.col("age_at_entry") < 0)
    )
    if outside.height:
        msg = (
            f"{outside.height} generated policies cannot be kept inside their "
            f"term and inside the mortality table (top age {top_age})."
        )
        raise ValueError(msg)
    return points


def write_lifelib_csv(df: pl.DataFrame, output_path: Path) -> None:
    """Write model points in lifelib CSV format."""
    df.write_csv(output_path)


def main() -> None:
    """Generate all model point sets."""
    parser = argparse.ArgumentParser(description="Generate scaled model points")
    parser.add_argument("--level", type=int, help="Single level (4 or 5)")
    parser.add_argument("--size", type=int, help="Single size (1000, 10000, 100000)")
    parser.add_argument(
        "--for-comparison",
        action="store_true",
        help=(
            "Level 4 only, every policy inside its term and the mortality table, "
            "written as comparison_l4_<size>.parquet for the lifelib comparison"
        ),
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help="Output directory (default: evals/benchmarks/model_points/)",
    )
    args = parser.parse_args()

    output_dir = Path(args.output_dir) if args.output_dir else (
        Path(__file__).resolve().parent / "model_points"
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    levels = {f"l{args.level}": SOURCES[f"l{args.level}"]} if args.level else SOURCES
    if args.for_comparison:
        levels = {"l4": SOURCES["l4"]}
    prefix = "comparison_" if args.for_comparison else ""
    sizes = [args.size] if args.size else SIZES

    for level_key, source_path in levels.items():
        print(f"Loading source: {source_path}")
        source_mp = pl.read_parquet(source_path)
        print(f"  Source rows: {len(source_mp)}, columns: {source_mp.columns}")

        for size in sizes:
            out_path = output_dir / f"{prefix}{level_key}_{size // 1000}k.parquet"
            print(f"  Generating {size:,} points → {out_path}")
            scaled = generate_model_points(
                source_mp, size, within_term=args.for_comparison
            )
            scaled.write_parquet(out_path)
            print(f"    Written: {out_path.stat().st_size / 1024:.0f} KB")
            # Also write lifelib-format CSV
            csv_path = out_path.with_suffix(".csv")
            print(f"    Writing lifelib CSV → {csv_path}")
            write_lifelib_csv(scaled, csv_path)

    print("Done.")


if __name__ == "__main__":
    main()
