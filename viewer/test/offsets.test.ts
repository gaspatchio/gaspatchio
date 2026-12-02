// SPDX-FileCopyrightText: 2026 Opio Inc.
//
// SPDX-License-Identifier: Apache-2.0

/**
 * A read at two periods states both (§9).
 *
 * `a - a.projection.previous_period()` reads `a` at the period being computed
 * and one period back, and the producer writes one transformation per period:
 * one with no `offset`, one with `-1`. A missing offset means "this period"
 * and nothing else, so the page must read every entry rather than the first —
 * the first alone would say the formula read only this period. The level-4
 * fixture predates the rule, so these cases hand its shifted read the facet a
 * two-period read now writes and read it back through the index, the proof
 * panel and the label the cone draws.
 */

import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { buildIndex } from "../src/reader/index";
import { parseArtifacts } from "../src/reader/parse";
import { offsetsLabel } from "../src/reader/periods";
import { proofOf } from "../src/reader/proof";
import type { Artifact, Narrowing } from "../src/reader/types";
import { operandCells } from "../src/views/operands";

function load(): Artifact {
  const r = parseArtifacts([
    readFileSync(new URL("../fixtures/level4.json", import.meta.url), "utf8"),
  ]);
  if (r.refused) throw new Error(r.sentence);
  return r.artifacts[0]!;
}

const SHIFTED = "shifted_growth@1";
const GROWTH = "combined_growth_factor@1";
const CURSOR = 12;

/** Level 4 with its shifted read stated as a read at this period and the last. */
function level4ReadAtTwoPeriods(): Artifact {
  const artifact = load();
  const node = artifact.nodes.find((one) => one.id === SHIFTED);
  const read = node?.facets.gaspatchio_column_transformation?.reads.find(
    (one) => one.source === GROWTH,
  );
  if (read === undefined) throw new Error("the fixture's shifted read is missing");
  read.transformations = [
    { type: "DIRECT", subtype: "TRANSFORMATION" },
    { type: "DIRECT", subtype: "TRANSFORMATION", offset: -1 },
  ];
  return artifact;
}

describe("a read at one period", () => {
  const index = buildIndex(load());

  it("states the one period it read, as it always did", () => {
    expect(index.offsetsOf(SHIFTED, GROWTH)).toEqual([-1]);
    expect(index.offsetOf(SHIFTED, GROWTH)).toBe(-1);
    expect(index.offsetsOf("net_cf@1", "premiums@1")).toEqual([0]);
  });
});

describe("a read at two periods", () => {
  const index = buildIndex(level4ReadAtTwoPeriods());

  it("states both periods, this one first", () => {
    expect(index.offsetsOf(SHIFTED, GROWTH)).toEqual([0, -1]);
  });

  it("has no one offset to give", () => {
    expect(index.offsetOf(SHIFTED, GROWTH)).toBeUndefined();
  });

  it("writes one proof line per period read", () => {
    const proof = proofOf(index, SHIFTED, CURSOR);
    const lines = proof.lines.filter((line) => line.operand === GROWTH);
    expect(lines.map((line) => line.offset)).toEqual([undefined, -1]);
    expect(lines.map((line) => line.text.split(" = ")[0])).toEqual([
      `combined_growth_factor[${CURSOR}]`,
      `combined_growth_factor[${CURSOR - 1}]`,
    ]);
  });
});

/** Level 4 with its shifted read stated as `transformations`. */
function level4Reading(transformations: Narrowing[]): Artifact {
  const artifact = load();
  const node = artifact.nodes.find((one) => one.id === SHIFTED);
  const read = node?.facets.gaspatchio_column_transformation?.reads.find(
    (one) => one.source === GROWTH,
  );
  if (read === undefined) throw new Error("the fixture's shifted read is missing");
  read.transformations = transformations;
  return artifact;
}

const LAST: Narrowing = { type: "DIRECT", subtype: "TRANSFORMATION", offset: -1 };
const NEXT: Narrowing = { type: "DIRECT", subtype: "TRANSFORMATION", offset: 1 };
const NOW: Narrowing = { type: "DIRECT", subtype: "TRANSFORMATION" };
/** The producer's honest "this window cannot be written": a shift moved it inward. */
const UNSTATED: Narrowing = { type: "DIRECT", subtype: "AGGREGATION" };
const TO_DATE: Narrowing = { type: "DIRECT", subtype: "AGGREGATION", periods: { from: "first", to: 0 } };
const BEFORE_NOW: Narrowing = {
  type: "DIRECT",
  subtype: "AGGREGATION",
  periods: { from: "first", to: -1 },
};

/** The rows of `GROWTH` the grid outlines for the shifted node at the cursor. */
function outlined(index: ReturnType<typeof buildIndex>): number[] {
  return (operandCells(index, SHIFTED, CURSOR).get(GROWTH) ?? []).map((cell) => cell.period);
}

function range(from: number, to: number): number[] {
  return Array.from({ length: to - from + 1 }, (_, at) => from + at);
}

describe("an aggregation whose window the file does not state", () => {
  // `cum_sum(a.next_period()) + a.previous_period()`: the sum reads a[1..t+1],
  // which no window the format has can say, so the file states none.
  const index = buildIndex(level4Reading([LAST, UNSTATED]));

  it("claims no period for it: only the shifted read is a period", () => {
    expect(index.offsetsOf(SHIFTED, GROWTH)).toEqual([-1]);
    expect(index.offsetOf(SHIFTED, GROWTH)).toBe(-1);
    expect(offsetsLabel(index.offsetsOf(SHIFTED, GROWTH))).toBe("t−1");
  });

  it("outlines and proves the shifted cell alone", () => {
    expect(outlined(index)).toEqual([CURSOR - 1]);
    const lines = proofOf(index, SHIFTED, CURSOR).lines.filter((line) => line.operand === GROWTH);
    expect(lines.map((line) => line.text.split(" = ")[0])).toEqual([
      `combined_growth_factor[${CURSOR - 1}]`,
    ]);
  });
});

describe("a read that states a window and a period beside it", () => {
  it("outlines the window and the shifted cell, `cum_sum(a) - a.prev`", () => {
    const index = buildIndex(level4Reading([LAST, TO_DATE]));
    expect(outlined(index)).toEqual(range(0, CURSOR));
    const cells = operandCells(index, SHIFTED, CURSOR).get(GROWTH) ?? [];
    expect(cells.find((cell) => cell.period === CURSOR - 1)).toEqual({
      period: CURSOR - 1,
      offset: -1,
      window: "first…t",
    });
  });

  it("outlines the cell ahead of the window, `accumulate(addend=a.prev) + a.next`", () => {
    const index = buildIndex(level4Reading([NEXT, BEFORE_NOW]));
    expect(outlined(index)).toEqual([...range(0, CURSOR - 1), CURSOR + 1]);
  });

  it("outlines this period beside a window that stops short of it, `cum_sum(a.prev) + a`", () => {
    const index = buildIndex(level4Reading([NOW, BEFORE_NOW]));
    expect(outlined(index)).toEqual(range(0, CURSOR));
  });

  it("gives the shifted value and the window a line each, the window on its own", () => {
    const index = buildIndex(level4Reading([LAST, TO_DATE]));
    const lines = proofOf(index, SHIFTED, CURSOR).lines.filter((line) => line.operand === GROWTH);
    expect(lines.map((line) => [line.offset, line.window])).toEqual([
      [-1, undefined],
      [undefined, "first…t"],
    ]);
  });

  it("gives each of two windows its own line", () => {
    const index = buildIndex(level4Reading([TO_DATE, BEFORE_NOW]));
    const lines = proofOf(index, SHIFTED, CURSOR).lines.filter((line) => line.operand === GROWTH);
    expect(lines.map((line) => line.window)).toEqual(["first…t", "first…t−1"]);
  });
});

describe("offsetsLabel", () => {
  it.each([
    [[-1], "t−1"],
    [[0, -1], "t, t−1"],
    [[0, -2, -1, 1], "t, t−2, t−1, t+1"],
    [[0], null],
    [[], null],
  ] as const)("writes %j as %s", (offsets, label) => {
    expect(offsetsLabel([...offsets])).toBe(label);
  });
});

/** Level 4 with its shifted node holding engine text, its read stated as `transformations`. */
function level4EngineNative(transformations: Narrowing[]): Artifact {
  const artifact = level4Reading(transformations);
  const node = artifact.nodes.find((one) => one.id === SHIFTED);
  if (node === undefined) throw new Error("the fixture's shifted node is missing");
  node.tier = "engine_native";
  return artifact;
}

describe("a read made by an engine fragment", () => {
  // `a.prev + pl.col("a").list.eval(pl.element().shift(-1))` reads a[t−1] and
  // a[t+1]. The fragment's read is claimed with no offset because its periods
  // cannot be seen (§9): that absence states no period, so nothing shows `t`.
  it("states only the shifted period beside a shift", () => {
    const index = buildIndex(level4EngineNative([NOW, LAST]));
    expect(index.offsetsOf(SHIFTED, GROWTH)).toEqual([-1]);
    expect(offsetsLabel(index.offsetsOf(SHIFTED, GROWTH))).toBe("t−1");
    expect(outlined(index)).toEqual([CURSOR - 1]);
    const lines = proofOf(index, SHIFTED, CURSOR).lines.filter((line) => line.operand === GROWTH);
    expect(lines.map((line) => line.text.split(" = ")[0])).toEqual([
      `combined_growth_factor[${CURSOR - 1}]`,
    ]);
  });

  it("states no period at all when it is the only read", () => {
    const index = buildIndex(level4EngineNative([NOW]));
    expect(index.offsetsOf(SHIFTED, GROWTH)).toEqual([]);
    expect(operandCells(index, SHIFTED, CURSOR).has(GROWTH)).toBe(false);
    const lines = proofOf(index, SHIFTED, CURSOR).lines.filter((line) => line.operand === GROWTH);
    expect(lines).toEqual([]);
  });
});
