# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Multi-state products: states, the moves between them, and what they pay.

``StateGraph`` declares a product whose lives move between states -- active,
disabled, lapsed, dead -- with a rate on each move, a clock counting the
periods a life has spent in a state where its rates or payments depend on
it, values fixed when a life enters a state, and payments made while in a
state or on a move.
"""

from gaspatchio.multistate.graph import StateGraph

__all__ = ["StateGraph"]
