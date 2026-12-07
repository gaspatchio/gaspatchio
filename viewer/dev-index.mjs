// SPDX-FileCopyrightText: 2026 Opio Inc.
//
// SPDX-License-Identifier: Apache-2.0

/**
 * The dev server's index rows, kept apart from the server so they can be
 * tested without starting it.
 *
 * An artifact's file name goes into a link twice: as the link's text, where
 * it is escaped for HTML, and as its href, where it is a URL path segment and
 * is percent-encoded. A name holding `?`, `#`, `%`, a space or a double quote
 * then still opens its artifact: the server decodes the path before it looks
 * the name up.
 */

/** `text` with the characters that would end an element or an attribute. */
export function escaped(text) {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

/** The path an artifact is served at, encoded as one URL path segment. */
export function artifactHref(name) {
  return `/${encodeURIComponent(name)}`;
}

/** One index row: the artifact's link and its size. */
export function indexRow(file) {
  return (
    `<li><a href="${artifactHref(file.name)}">${escaped(file.name)}</a>` +
    `<span>${(file.bytes / 1_000_000).toFixed(2)} MB</span></li>`
  );
}

/**
 * The artifact a request path names, or `undefined`.
 *
 * The path is decoded first, so a link from `artifactHref` finds its name. A
 * name is looked up as it stands before a trailing `.html` is read as the
 * page suffix someone typed: an artifact whose own name ends in `.html` is
 * still opened by its link. A malformed escape throws, for the caller to
 * answer.
 */
export function artifactAt(path, files) {
  const decoded = decodeURIComponent(path.slice(1));
  return (
    files.find((one) => one.name === decoded) ??
    files.find((one) => one.name === decoded.replace(/\.html$/, ""))
  );
}
