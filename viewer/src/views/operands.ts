// SPDX-FileCopyrightText: 2026 Opio Inc.
//
// SPDX-License-Identifier: Apache-2.0

/**
 * Which cells the grid outlines for the node a reader has selected.
 *
 * Read off the narrowing facet and nothing else (§9): an `offset` puts the
 * outline that many rows from the cursor, a window — `periods` or `position` —
 * outlines every cell of the run it names. Kept out of `Grid.tsx` so the rule
 * can be tested without drawing a grid.
 */

import type { Index } from "../reader/index";
import { seesPeriods, windowLabel, windowRows } from "../reader/periods";

/** Where the outline for one read sits, and the offset or window that put it there. */
export interface Operand {
  period: number;
  offset?: number;
  window?: string;
}

/**
 * The cells each source of `nodeId` is outlined at, with the cursor on `period`.
 *
 * @param index - The index.
 * @param nodeId - The selected node.
 * @param period - The row cursor.
 * @returns source → its outlined cells; a source with none is absent.
 */
export function operandCells(index: Index, nodeId: string, period: number): Map<string, Operand[]> {
  const found = new Map<string, Operand[]>();
  for (const source of index.readsOf.get(nodeId) ?? []) {
    if (found.has(source)) continue;
    const cells = new Map<number, Operand>();
    // Every cell of every window the read states, the first window's label on
    // a cell two of them cover. The run is the source's own, which on a
    // per-policy timeline may be shorter than the grid's.
    const windows = index.windowsOf(nodeId, source);
    const length = index.timeline(source)?.length ?? index.periods;
    for (const window of windows) {
      const label = windowLabel(window) ?? "";
      for (const row of windowRows(window, period, length)) {
        if (!cells.has(row)) cells.set(row, { period: row, window: label });
      }
    }
    // And one cell per period the read reached outside any window: a read at
    // this period and the last outlines both, and a shifted read beside a
    // window outlines its cell whether or not the window covers it. A read
    // stating neither is read at this period (§9) — except on a node whose
    // periods cannot be seen, where it states none and nothing is outlined. A
    // read pointing off either end of the sampled timeline has no cell to
    // outline, and the page says nothing rather than outlining the edge.
    const offsets = index.offsetsOf(nodeId, source);
    const bare = windows.length === 0 && seesPeriods(index.nodes.get(nodeId)) ? [0] : [];
    const reached = offsets.length > 0 ? offsets : bare;
    for (const offset of reached) {
      const row = period + offset;
      if (row < 0 || row >= index.periods) continue;
      const cell = cells.get(row) ?? { period: row };
      if (offset !== 0) cell.offset = offset;
      cells.set(row, cell);
    }
    if (cells.size > 0) {
      found.set(source, [...cells.values()].sort((one, other) => one.period - other.period));
    }
  }
  return found;
}
