// SPDX-FileCopyrightText: 2026 Opio Inc.
//
// SPDX-License-Identifier: Apache-2.0

// The dev server's index links open the artifact they name, whatever the file
// name holds. A name with `?`, `#`, `%`, a space or a double quote was written
// into the href as it stood, so the link went to a different path, or ended
// the attribute and broke the page.

import { describe, expect, it } from "vitest";

// @ts-expect-error -- a plain .mjs module beside the dev server, untyped
import { artifactHref, escaped, indexRow } from "../dev-index.mjs";

const NAMES = [
  "plain",
  "with space",
  "hash#one",
  "query?two",
  'quote"three',
  "percent%41four",
  "all # ? % \" of them",
];

/** How the dev server finds the artifact a request names. */
function served(requestUrl: string): string {
  const path = requestUrl.split("?")[0];
  return decodeURIComponent(path.slice(1)).replace(/\.html$/, "");
}

/** How shots.mjs reads the pages off the index. */
function readBack(html: string): { href: string; name: string }[] {
  return [...html.matchAll(/href="\/([^"]+)"/g)].map((match) => ({
    href: match[1],
    name: decodeURIComponent(match[1]),
  }));
}

describe("the dev server's index rows", () => {
  it.each(NAMES)("a link to %j opens that artifact", (name) => {
    const row = indexRow({ name, bytes: 1_250_000 });
    const [link] = readBack(row);
    expect(link.name).toBe(name);
    expect(served(`/${link.href}`)).toBe(name);
  });

  it.each(NAMES)("the row for %j is one well-formed link", (name) => {
    const row = indexRow({ name, bytes: 1_250_000 });
    expect(row.match(/<a /g)).toHaveLength(1);
    expect(row).toContain(`>${escaped(name)}</a>`);
    expect(row).toContain("1.25 MB");
  });

  it("encodes the name as one path segment", () => {
    expect(artifactHref('a b#c?d"e%f')).toBe("/a%20b%23c%3Fd%22e%25f");
  });

  it("escapes a quote in text as well as the element characters", () => {
    expect(escaped('<a href="x">&')).toBe("&lt;a href=&quot;x&quot;&gt;&amp;");
  });

  it("lists every name, in order, when the index has several", () => {
    const html = NAMES.map((name) => indexRow({ name, bytes: 0 })).join("\n");
    expect(readBack(html).map(({ name }) => name)).toEqual(NAMES);
  });
});
