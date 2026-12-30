# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""MortalityTable construction + validation tests."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from typing import TYPE_CHECKING

import numpy as np
import pytest

from gaspatchio.mortality._mortality_table import MortalityTable

if TYPE_CHECKING:
    from gaspatchio.assumptions import Table


class TestMortalityTableConstruction:
    """Frozen MortalityTable with structure/age_basis/select_period validation."""

    def test_aggregate_basic_construction(self, aggregate_table: Table) -> None:
        """Aggregate construction stores table reference + metadata.

        select_period defaults to None.
        """
        m = MortalityTable(
            table=aggregate_table,
            age_basis="age_last_birthday",
            structure="aggregate",
        )
        assert m.table is aggregate_table
        assert m.age_basis == "age_last_birthday"
        assert m.structure == "aggregate"
        assert m.select_period is None

    def test_select_ultimate_requires_select_period(
        self,
        select_ultimate_table: Table,
    ) -> None:
        """select_ultimate without select_period raises ValueError."""
        with pytest.raises(ValueError, match="select_period"):
            MortalityTable(
                table=select_ultimate_table,
                age_basis="age_last_birthday",
                structure="select_ultimate",
            )

    def test_select_ultimate_with_select_period_constructs(
        self,
        select_ultimate_table: Table,
    ) -> None:
        """select_ultimate with positive select_period constructs."""
        m = MortalityTable(
            table=select_ultimate_table,
            age_basis="age_last_birthday",
            structure="select_ultimate",
            select_period=10,
        )
        assert m.structure == "select_ultimate"
        assert m.select_period == 10

    @pytest.mark.parametrize("written", [10, 10.0, np.int64(10), np.float32(10)])
    def test_a_whole_select_period_is_an_int_however_it_is_written(
        self, select_ultimate_table: Table, written: object
    ) -> None:
        """10 and 10.0 are one period, and one identity."""
        tables = [
            MortalityTable(
                table=select_ultimate_table,
                age_basis="age_last_birthday",
                structure="select_ultimate",
                select_period=period,  # type: ignore[arg-type]
            )
            for period in (written, 10)
        ]
        assert type(tables[0].select_period) is int
        assert tables[0] == tables[1]
        assert tables[0].source_sha() == tables[1].source_sha()

    @pytest.mark.parametrize(
        "written", [5.5, float("nan"), float("inf"), True, "5", 0, 0.0, -1]
    )
    def test_a_select_period_that_is_not_a_positive_whole_number_is_refused(
        self, select_ultimate_table: Table, written: object
    ) -> None:
        """No duration can be held at half a period."""
        with pytest.raises(ValueError, match="select_period must be a positive"):
            MortalityTable(
                table=select_ultimate_table,
                age_basis="age_last_birthday",
                structure="select_ultimate",
                select_period=written,  # type: ignore[arg-type]
            )

    def test_aggregate_rejects_select_period(self, aggregate_table: Table) -> None:
        """select_period only valid for structure='select_ultimate'."""
        with pytest.raises(ValueError, match="select_period"):
            MortalityTable(
                table=aggregate_table,
                age_basis="age_last_birthday",
                structure="aggregate",
                select_period=10,
            )

    def test_joint_basic_construction(self, joint_life_table: Table) -> None:
        """Joint structure constructs without select_period."""
        m = MortalityTable(
            table=joint_life_table,
            age_basis="age_last_birthday",
            structure="joint",
        )
        assert m.structure == "joint"
        assert m.select_period is None

    def test_invalid_age_basis_raises(self, aggregate_table: Table) -> None:
        """Unknown age_basis raises ValueError."""
        with pytest.raises(ValueError, match="age_basis"):
            MortalityTable(
                table=aggregate_table,
                age_basis="age_curtate",  # type: ignore[arg-type]
                structure="aggregate",
            )

    def test_invalid_structure_raises(self, aggregate_table: Table) -> None:
        """Unknown structure raises ValueError."""
        with pytest.raises(ValueError, match="structure"):
            MortalityTable(
                table=aggregate_table,
                age_basis="age_last_birthday",
                structure="multi_decrement",  # type: ignore[arg-type]
            )

    def test_age_nearest_birthday_accepted(self, aggregate_table: Table) -> None:
        """age_nearest_birthday is a valid age_basis."""
        m = MortalityTable(
            table=aggregate_table,
            age_basis="age_nearest_birthday",
            structure="aggregate",
        )
        assert m.age_basis == "age_nearest_birthday"

    def test_is_frozen(self, aggregate_table: Table) -> None:
        """Dataclass is frozen -- assignment raises FrozenInstanceError."""
        m = MortalityTable(
            table=aggregate_table,
            age_basis="age_last_birthday",
            structure="aggregate",
        )
        with pytest.raises(FrozenInstanceError):
            m.something = 42  # type: ignore[misc]


class TestPublicAPI:
    """MortalityTable reachable via top-level and subpackage imports."""

    def test_mortality_table_importable_from_subpackage(self) -> None:
        """Subpackage re-export is the same object as the private implementation."""
        from gaspatchio.mortality import MortalityTable
        from gaspatchio.mortality._mortality_table import MortalityTable as Private

        assert MortalityTable is Private

    def test_top_level_import(self) -> None:
        """Gaspatchio has a MortalityTable attribute."""
        import gaspatchio

        assert hasattr(gaspatchio, "MortalityTable")

    def test_top_level___all___includes_mortality_table(self) -> None:
        """gaspatchio.__all__ includes 'MortalityTable'."""
        import gaspatchio

        assert "MortalityTable" in gaspatchio.__all__
