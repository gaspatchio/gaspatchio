# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A read of a product's lives, through the product's own door.

The frame's and the graph's tests read a product's lives with ``read``, which
is ``graph.occupancy(af, ...)``: the valuation is prepared and filed, and the
read carries the ``state_graph.occupancy`` call as its node, lowered where the
column is assigned.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

    from gaspatchio import ActuarialFrame
    from gaspatchio.column.expression_proxy import ExpressionProxy
    from gaspatchio.multistate import StateGraph


def read(  # noqa: PLR0913 -- the valuation's arguments, as the product's call takes them
    af: ActuarialFrame,
    graph: StateGraph,
    *,
    state: str,
    given: str | None = None,
    time_in: object = None,
    entry: Mapping[str, object] | None = None,
) -> ExpressionProxy:
    """Return the expected lives in ``state``, read through ``graph.occupancy``."""
    return graph.occupancy(af, state=state, given=given, time_in=time_in, entry=entry)
