# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Dimension implementations for the new assumption table API."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import polars as pl
from loguru import logger

from gaspatchio._warning import warn

if TYPE_CHECKING:
    from ._strategies import FillStrategy, OverflowStrategy


class Dimension(ABC):
    """Base class for all dimension types."""

    @abstractmethod
    def process(self, df: pl.DataFrame) -> pl.DataFrame:
        """Process the dimension on the given DataFrame."""

    @abstractmethod
    def validate(self, df: pl.DataFrame) -> None:
        """Validate this dimension can be applied to the DataFrame."""


@dataclass
class DataDimension(Dimension):
    """Map a data column directly to a dimension."""

    column: str
    rename_to: str | None = None
    dtype: pl.DataType | None = None  # Force specific dtype

    def validate(self, df: pl.DataFrame) -> None:
        """Validate this dimension can be applied to the DataFrame."""
        if self.column not in df.columns:
            available_cols = ", ".join(df.columns)
            msg = (
                f"Column '{self.column}' not found in DataFrame.\n"
                f"Available columns: {available_cols}"
            )
            raise ValueError(msg)

        if self.dtype is not None:
            current_dtype = df[self.column].dtype
            if current_dtype != self.dtype:
                logger.warning(
                    f"Column '{self.column}' has dtype {current_dtype}, "
                    f"but {self.dtype} was specified. Will attempt conversion.",
                )

    def _refuse_a_key_that_is_not_whole(self, df: pl.DataFrame) -> None:
        """Refuse a key an integer ``dtype`` would truncate, or a flag read as 0/1.

        Raises:
            ValueError: The column holds a value that is not a whole number,
                or flags, under a declared integer ``dtype``.

        """
        source = df[self.column]
        if source.dtype == pl.Boolean:
            msg = (
                f"DataDimension('{self.column}', dtype={self.dtype}) declares "
                f"whole-number keys, and '{self.column}' holds flags (True/False), "
                "which are not numbers. Key the table by the flag as it is, or "
                "map it to the numbers you mean before building the table."
            )
            raise ValueError(msg)
        if source.dtype == pl.String:
            source = source.str.strip_chars().cast(pl.Float64, strict=False)
        if not (source.dtype.is_float() or source.dtype.is_decimal()):
            return
        values = source.cast(pl.Float64)
        not_whole = values.is_not_null() & (values != values.floor())
        if not not_whole.any():
            return
        row = int(not_whole.arg_max() or 0)
        held = df[self.column][row]
        msg = (
            f"DataDimension('{self.column}', dtype={self.dtype}) declares "
            f"whole-number keys, and '{self.column}' holds {held!r} at source row "
            f"{row}, which is not one; the cast would cut it to {int(values[row])} "
            "and a lookup there would answer this row's value. Keep the key as "
            "it is (leave dtype out), or round it in the source the way you mean."
        )
        raise ValueError(msg)

    def process(self, df: pl.DataFrame) -> pl.DataFrame:
        """Process the dimension on the given DataFrame."""
        self.validate(df)

        result = df

        # An integer key is read only from whole numbers: a cast would cut
        # 40.9 to 40 and answer a lookup at 40 with the 40.9 row's rate.
        declares_integer = getattr(self.dtype, "is_integer", None)
        if callable(declares_integer) and declares_integer():
            self._refuse_a_key_that_is_not_whole(result)

        # Apply dtype conversion if specified
        if self.dtype is not None:
            try:
                # For numeric conversions, try Float64 first if needed
                current_dtype = result[self.column].dtype
                if current_dtype == pl.String and self.dtype in (pl.Int32, pl.Int64):
                    # String to int needs to go through float first
                    result = result.with_columns(
                        pl.col(self.column).cast(pl.Float64).cast(self.dtype),
                    )
                else:
                    result = result.with_columns(pl.col(self.column).cast(self.dtype))
                logger.debug(f"Converted column '{self.column}' to {self.dtype}")
            # Polars refuses a value it cannot cast with a PolarsError, and a
            # dtype that is not one (the string "Int64", say) with a TypeError.
            except (pl.exceptions.PolarsError, TypeError) as e:
                msg = f"Failed to convert column '{self.column}' to {self.dtype}: {e}"
                raise ValueError(msg) from e

        # Apply rename if specified
        if self.rename_to is not None and self.rename_to != self.column:
            result = result.rename({self.column: self.rename_to})
            logger.debug(f"Renamed column '{self.column}' to '{self.rename_to}'")

        return result


@dataclass
class MeltDimension(Dimension):
    """Melt wide columns into a long format dimension."""

    columns: list[str]
    name: str = "variable"
    overflow: OverflowStrategy | None = None
    fill: FillStrategy | None = None

    def validate(self, df: pl.DataFrame) -> None:
        """Validate this dimension can be applied to the DataFrame."""
        missing_columns = [col for col in self.columns if col not in df.columns]
        if missing_columns:
            available_cols = ", ".join(df.columns)
            msg = (
                f"Columns {missing_columns} not found in DataFrame.\n"
                f"Available columns: {available_cols}"
            )
            raise ValueError(msg)

        # Check for naming conflicts
        if self.name in df.columns and self.name not in self.columns:
            msg = (
                f"Dimension name '{self.name}' conflicts with existing column. "
                f"Choose a different name or include it in columns to melt."
            )
            raise ValueError(msg)

    def process(self, df: pl.DataFrame) -> pl.DataFrame:
        """Process the dimension on the given DataFrame."""
        self.validate(df)

        # Get other columns (not being melted)
        other_columns = [col for col in df.columns if col not in self.columns]

        # Perform the melt operation. A melted column may carry the dimension's
        # own name, or "value"; Polars refuses an output named after a column
        # it is still reading, so the two outputs are named afterwards.
        melted, rate = "__gaspatchio_melted", "__gaspatchio_rate"
        result = df.unpivot(
            index=other_columns,
            on=self.columns,
            variable_name=melted,
            value_name=rate,
        ).rename({melted: self.name, rate: "value"})

        logger.debug(
            f"Melted {len(self.columns)} columns into dimension '{self.name}'. "
            f"Shape: {df.shape} -> {result.shape}",
        )

        # Apply overflow strategy if specified
        if self.overflow is not None:
            result = self.overflow.apply(result, self.name)
            logger.debug(f"Applied overflow strategy to dimension '{self.name}'")

        # Apply fill strategy if specified
        if self.fill is not None:
            # Fill within each group defined by the non-dimension columns, so a
            # null in one group is never filled from a neighbouring group's
            # value. The strategy applies a window (`.over(group_columns)`)
            # expression; passing no group columns fills globally.
            valid_group_columns = [col for col in other_columns if isinstance(col, str)]
            result = self.fill.apply(result, group_columns=valid_group_columns)
            logger.debug(f"Applied fill strategy to dimension '{self.name}'")

        return result


@dataclass
class CategoricalDimension(Dimension):
    """Add a constant categorical value as a dimension."""

    value: Any
    name: str | None = None  # Auto-generated if not provided

    def __post_init__(self) -> None:
        """Auto-generate name if not provided."""
        if self.name is None:
            # Generate a name based on the value
            if isinstance(self.value, str):
                # Use the string value as name (cleaned up)
                cleaned = self.value.lower().strip().replace(" ", "_").replace("-", "_")
                # Remove any leading/trailing underscores
                cleaned = cleaned.strip("_")
                self.name = cleaned
            else:
                # Use a generic name with the value
                self.name = f"category_{self.value}"

    def validate(self, df: pl.DataFrame) -> None:
        """Validate this dimension can be applied to the DataFrame."""
        if self.name in df.columns:
            msg = (
                f"Column '{self.name}' already exists in DataFrame. "
                f"Choose a different name for the categorical dimension."
            )
            raise ValueError(msg)

    def process(self, df: pl.DataFrame) -> pl.DataFrame:
        """Process the dimension on the given DataFrame."""
        self.validate(df)

        # Construction always names the dimension; only setting the name back
        # to None afterwards leaves it without one.
        if self.name is None:
            msg = "CategoricalDimension has no name: give it the column name to add"
            raise TypeError(msg)

        # Add the categorical column
        result = df.with_columns(pl.lit(self.value).alias(self.name))

        logger.debug(
            f"Added categorical dimension '{self.name}' with value {self.value!r}",
        )

        return result


@dataclass
class ComputedDimension(Dimension):
    """Compute a dimension from existing columns."""

    expression: pl.Expr
    name: str

    def validate(self, df: pl.DataFrame) -> None:
        """Validate this dimension can be applied to the DataFrame."""
        if self.name in df.columns:
            warn(
                f"Column '{self.name}' already exists and will be overwritten "
                f"by the computed dimension of that name. Give the dimension "
                f"another name to keep the column.",
            )

        # Try to validate the expression by running it on a sample
        try:
            # Test with first row only to check syntax
            sample = df.head(1)
            sample.with_columns(self.expression.alias("__test__"))
        except Exception as e:
            msg = f"Invalid expression for computed dimension '{self.name}': {e}"
            raise ValueError(msg) from e

    def process(self, df: pl.DataFrame) -> pl.DataFrame:
        """Process the dimension on the given DataFrame."""
        self.validate(df)

        # Apply the computed expression
        result = df.with_columns(self.expression.alias(self.name))

        logger.debug(f"Added computed dimension '{self.name}'")

        return result
